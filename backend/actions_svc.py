"""动作向 API：开浇注、占模具、状态推进。"""
from __future__ import annotations

import sqlite3
from typing import Any

from backend.casting import jobs as job_svc
from backend.config import (
    JOB_STATUS_CURING,
    JOB_STATUS_DEMOLD,
    JOB_STATUS_DRAFT,
    JOB_STATUS_POURING,
    JOB_STATUS_SCRAP,
    JOB_STATUS_SHADOW,
)
from backend.cure import bays as bay_svc
from backend.db import utc_now
from backend.inventory import pails as pail_svc
from backend.rules import RuleError, require_non_empty, require_positive
from backend import validators as vld
from backend import weighing


def claim_mold(
    conn: sqlite3.Connection,
    *,
    mold_id: int,
    job_id: int,
    lane: str,
    operator: str,
) -> dict[str, Any]:
    lane_val = vld.lint_lane(require_non_empty(lane, "车道不能为空"))
    mold = conn.execute("SELECT * FROM molds WHERE id = ?", (mold_id,)).fetchone()
    if not mold:
        raise RuleError("模具不存在")
    job = job_svc.get_job(conn, job_id)
    if int(job["mold_id"]) != int(mold_id):
        raise RuleError("工单与模具不匹配")
    active = conn.execute(
        """
        SELECT * FROM mold_claims
        WHERE mold_id = ? AND active = 1 AND job_id <> ?
        """,
        (mold_id, job_id),
    ).fetchone()
    if active:
        raise RuleError("同模具双路抢占用：已有活动占用")
    own = conn.execute(
        """
        SELECT * FROM mold_claims
        WHERE mold_id = ? AND job_id = ? AND active = 1
        """,
        (mold_id, job_id),
    ).fetchone()
    if own:
        return {"ok": True, "claim_id": own["id"], "message": "已占用"}
    now = utc_now()
    cur = conn.execute(
        """
        INSERT INTO mold_claims (mold_id, job_id, lane, claimed_by, claimed_at, active)
        VALUES (?,?,?,?,?,1)
        """,
        (mold_id, job_id, lane_val, operator, now),
    )
    conn.execute(
        "UPDATE molds SET status = '占用', last_job_id = ? WHERE id = ?",
        (job_id, mold_id),
    )
    job_svc.append_timeline(conn, job_id, "占模", f"模具 {mold['mold_code']} 车道 {lane_val}")
    conn.commit()
    return {"ok": True, "claim_id": cur.lastrowid}


def release_mold_claim(conn: sqlite3.Connection, job_id: int, operator: str) -> None:
    rows = conn.execute(
        "SELECT * FROM mold_claims WHERE job_id = ? AND active = 1", (job_id,)
    ).fetchall()
    if not rows:
        return
    now = utc_now()
    for row in rows:
        conn.execute(
            """
            UPDATE mold_claims SET active = 0, released_at = ? WHERE id = ?
            """,
            (now, row["id"]),
        )
        conn.execute(
            "UPDATE molds SET status = '空闲' WHERE id = ?", (row["mold_id"],)
        )
    job_svc.append_timeline(conn, job_id, "释模", "模具占用已释放")
    conn.commit()


def start_pour(
    conn: sqlite3.Connection,
    *,
    job_id: int,
    vacuum_kpa: float,
    clamp_ok: bool,
    operator: str,
) -> dict[str, Any]:
    job = job_svc.get_job(conn, job_id)
    if job["status"] not in (JOB_STATUS_DRAFT, JOB_STATUS_POURING):
        raise RuleError("当前状态不允许开浇注")
    mold = conn.execute("SELECT * FROM molds WHERE id = ?", (job["mold_id"],)).fetchone()
    if not mold:
        raise RuleError("模具不存在")
    if not int(mold["vacuum_line_ok"]):
        raise RuleError("真空未达线禁开浇注")
    vac = vld.check_vacuum_reading(require_positive(vacuum_kpa, "真空度读数无效"))
    claim = conn.execute(
        "SELECT id FROM mold_claims WHERE job_id = ? AND active = 1", (job_id,)
    ).fetchone()
    if not claim:
        raise RuleError("须先占模具再开浇注")
    if not clamp_ok or not int(mold["clamp_sensor_ok"]):
        raise RuleError("模具未合模到位禁开浇注")
    now = utc_now()
    conn.execute(
        """
        UPDATE casting_jobs
        SET status = ?, vacuum_kpa = ?, clamp_ok = 1, updated_at = ?, operator = ?
        WHERE id = ?
        """,
        (JOB_STATUS_POURING, vac, now, operator, job_id),
    )
    job_svc.append_timeline(conn, job_id, "开浇注", f"真空 {vac} kPa")
    conn.commit()
    return job_svc.get_job(conn, job_id)


def record_same_pen_weigh(
    conn: sqlite3.Connection,
    *,
    job_id: int,
    pour_weight_g: float | None,
    return_weight_g: float | None,
    operator: str,
    basin_scraped: bool = True,
    pen_code: str | None = None,
) -> dict[str, Any]:
    """甲写法 · 动作写口服务的同笔写口。

    浇出克数与刮净余料回称折入同一数据库事务：先做全部门禁与咬合校验，
    随后写 ``weigh_pens`` 正式笔、同事务更新工单正式两栏、结算料桶
    （浇出扣桶 + 余料回桶）与时间线，最后一次 commit。
    任一环节失败 → rollback，整包打回，正式重量行零改。
    """
    job = job_svc.get_job(conn, job_id)
    if job["status"] != JOB_STATUS_POURING:
        raise RuleError("仅浇注中可记重量")
    if not int(job["clamp_ok"]):
        raise RuleError("模具未合模到位禁记浇注重量")
    if int(job["archived"]):
        raise RuleError("浇注归档后禁改配比点")

    # 咬合校验（缺一边 / 未刮净 / 超量程 / 平衡不成立都在此拦截，尚无写入）
    diff_g = weighing.check_bite(
        pour_weight_g, return_weight_g, basin_scraped=basin_scraped
    )
    pw = float(pour_weight_g)  # type: ignore[arg-type]
    rw = float(return_weight_g)  # type: ignore[arg-type]
    now = utc_now()

    try:
        pen = weighing.insert_aligned_pen(
            conn,
            job_id=job_id,
            pail_id=job.get("pail_id"),
            mode=weighing.MODE_JIA,
            pour_g=pw,
            return_g=rw,
            basin_scraped=basin_scraped,
            diff_g=diff_g,
            operator=operator,
            pen_code=pen_code,
        )
        conn.execute(
            """
            UPDATE casting_jobs
            SET pour_weight_g = ?, return_weight_g = ?, updated_at = ?, operator = ?
            WHERE id = ?
            """,
            (pw, rw, now, operator, job_id),
        )
        if job.get("pail_id"):
            pail_svc.settle_weigh_pen(
                conn,
                int(job["pail_id"]),
                pour_g=pw,
                return_g=rw,
                operator=operator,
                ref=pen["pen_code"],
                job_id=job_id,
                commit=False,
            )
        job_svc.append_timeline(
            conn,
            job_id,
            "同笔称重",
            f"笔 {pen['pen_code']}：浇出 {pw:g}g 与刮净回称 {rw:g}g "
            f"同笔对齐，轧差净耗 {diff_g:g}g",
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return {
        "ok": True,
        "pen": pen,
        "job": job_svc.get_job(conn, job_id),
        "alignment": weighing.job_alignment(conn, job_id),
    }


def record_weigh_lane(
    conn: sqlite3.Connection,
    *,
    job_id: int,
    lane: str,
    weight_g: float,
    operator: str,
    basin_scraped: bool = False,
    note_code: str | None = None,
) -> dict[str, Any]:
    """乙写法 · 浇出 / 回称两路分笔写口。

    两路各自独立落 ``weigh_lane_notes`` 并刷新该工单的影子差重条，
    不写工单正式两栏、不动料桶库存；并发下各写各的，靠 busy_timeout
    与短事务保证双双成功。
    """
    job = job_svc.get_job(conn, job_id)
    if job["status"] != JOB_STATUS_POURING:
        raise RuleError("仅浇注中可记称重分路")
    if not int(job["clamp_ok"]):
        raise RuleError("模具未合模到位禁记浇注重量")

    lane_val = str(lane or "").strip().lower()
    if lane_val not in weighing.LANES:
        raise RuleError("称重分路须为 pour(浇出) 或 return(余料回称)")

    if lane_val == weighing.LANE_POUR:
        w = vld.check_pour_weight(require_positive(weight_g, "浇出克数须为正"))
        scraped = False
    else:
        w = vld.check_return_weight(require_positive(weight_g, "余料回称重量须为正"))
        if not basin_scraped:
            raise RuleError(
                "余料盆须刮净后再回称：未确认刮净的回称不得落账"
            )
        scraped = True

    try:
        note = weighing.insert_lane_note(
            conn,
            job_id=job_id,
            lane=lane_val,
            weight_g=w,
            basin_scraped=scraped,
            operator=operator,
            note_code=note_code,
        )
        shadow = weighing.refresh_shadow_from_lanes(conn, job_id, operator=operator)
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return {"ok": True, "note": note, "shadow": shadow}


def promote_yi_pen(
    conn: sqlite3.Connection, *, job_id: int, operator: str
) -> dict[str, Any]:
    """乙写法 · 两数咬合后原子升正。

    校验最新浇出/回称分笔齐全且咬合 → 同一事务内写 aligned 笔、
    更新正式两栏、结算料桶、归并分笔、影子条置 promoted、写时间线。
    已对齐时幂等返回既有笔，不重复结算库存。
    """
    job = job_svc.get_job(conn, job_id)
    align = weighing.job_alignment(conn, job_id)
    if align["aligned"]:
        return {
            "ok": True,
            "promoted": False,
            "pen": align["pen"],
            "job": job_svc.get_job(conn, job_id),
            "alignment": align,
        }

    pair = weighing.latest_lane_pair(conn, job_id)
    pour_note = pair[weighing.LANE_POUR]
    ret_note = pair[weighing.LANE_RETURN]
    if not pour_note or not ret_note:
        raise RuleError(
            "浇出与回称两路未到齐，不能升正；未咬合差额只保留在影子差重条"
        )
    pw = float(pour_note["weight_g"])
    rw = float(ret_note["weight_g"])
    if not int(ret_note["basin_scraped"]):
        raise RuleError("余料盆未刮净，回称克数不得升正")
    diff_g = weighing.check_bite(pw, rw, basin_scraped=True)
    now = utc_now()

    try:
        pen = weighing.insert_aligned_pen(
            conn,
            job_id=job_id,
            pail_id=job.get("pail_id"),
            mode=weighing.MODE_YI,
            pour_g=pw,
            return_g=rw,
            basin_scraped=True,
            diff_g=diff_g,
            lane_note_ids=[int(pour_note["id"]), int(ret_note["id"])],
            operator=operator,
        )
        conn.execute(
            """
            UPDATE casting_jobs
            SET pour_weight_g = ?, return_weight_g = ?, updated_at = ?, operator = ?
            WHERE id = ?
            """,
            (pw, rw, now, operator, job_id),
        )
        if job.get("pail_id"):
            pail_svc.settle_weigh_pen(
                conn,
                int(job["pail_id"]),
                pour_g=pw,
                return_g=rw,
                operator=operator,
                ref=pen["pen_code"],
                job_id=job_id,
                commit=False,
            )
        weighing.mark_lanes_paired(conn, job_id, int(pen["id"]))
        weighing.mark_shadow_promoted(conn, job_id, int(pen["id"]))
        job_svc.append_timeline(
            conn,
            job_id,
            "同笔升正",
            f"笔 {pen['pen_code']}：影子差重 {diff_g:g}g 两数咬合，"
            f"原子升正为同笔正式账（浇出 {pw:g}g / 回称 {rw:g}g）",
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise

    return {
        "ok": True,
        "promoted": True,
        "pen": pen,
        "job": job_svc.get_job(conn, job_id),
        "alignment": weighing.job_alignment(conn, job_id),
    }


def record_pour_weight(
    conn: sqlite3.Connection,
    *,
    job_id: int,
    pour_weight_g: float,
    return_weight_g: float | None,
    operator: str,
    same_pen: bool = True,
    basin_scraped: bool = True,
) -> dict[str, Any]:
    """旧称重口兼容封装：F14 后只认同笔对齐这一种落法。"""
    if not same_pen:
        raise RuleError("浇注重量与余料回称须同笔对齐，分笔写入不算齐")
    result = record_same_pen_weigh(
        conn,
        job_id=job_id,
        pour_weight_g=pour_weight_g,
        return_weight_g=return_weight_g,
        operator=operator,
        basin_scraped=basin_scraped,
    )
    return result["job"]


def enter_curing(
    conn: sqlite3.Connection, job_id: int, bay_id: int, operator: str
) -> dict[str, Any]:
    job = job_svc.get_job(conn, job_id)
    if job["status"] != JOB_STATUS_POURING:
        raise RuleError("须先完成浇注段")
    # resincast-14：固化页只看房位；进入固化（已浇完）必须两栏同笔对齐
    weighing.assert_job_aligned(conn, job_id)
    now = utc_now()
    conn.execute(
        """
        UPDATE casting_jobs SET status = ?, updated_at = ?, operator = ? WHERE id = ?
        """,
        (JOB_STATUS_CURING, now, operator, job_id),
    )
    job_svc.append_timeline(conn, job_id, "固化", "进入固化计时")
    conn.commit()
    bay_svc.assign_job_to_bay(conn, bay_id=bay_id, job_id=job_id, operator=operator)
    return job_svc.get_job(conn, job_id)


def enter_demold(conn: sqlite3.Connection, job_id: int, operator: str) -> dict[str, Any]:
    job = job_svc.get_job(conn, job_id)
    if job["status"] != JOB_STATUS_CURING:
        raise RuleError("须固化完成后方可待脱模")
    now = utc_now()
    if job.get("bay_id"):
        bay_svc.release_bay(conn, int(job["bay_id"]), operator)
    conn.execute(
        """
        UPDATE casting_jobs SET status = ?, updated_at = ?, operator = ? WHERE id = ?
        """,
        (JOB_STATUS_DEMOLD, now, operator, job_id),
    )
    job_svc.append_timeline(conn, job_id, "待脱模", "固化结束等待脱模")
    conn.commit()
    return job_svc.get_job(conn, job_id)


def handle_wrong_pour(
    conn: sqlite3.Connection,
    job_id: int,
    *,
    mode: str,
    operator: str,
) -> dict[str, Any]:
    """错浇处置：整模报废或影子隔离择一。"""
    job = job_svc.get_job(conn, job_id)
    if job["status"] not in (JOB_STATUS_POURING, JOB_STATUS_CURING):
        raise RuleError("错浇处置仅适用于浇注或固化段")
    if mode not in ("scrap", "shadow"):
        raise RuleError("须选择整模报废或影子隔离")
    now = utc_now()
    st = JOB_STATUS_SCRAP if mode == "scrap" else JOB_STATUS_SHADOW
    conn.execute(
        """
        UPDATE casting_jobs SET status = ?, updated_at = ?, operator = ?, note = ?
        WHERE id = ?
        """,
        (st, now, operator, f"错浇处置:{mode}", job_id),
    )
    release_mold_claim(conn, job_id, operator)
    job_svc.append_timeline(conn, job_id, "错浇", st)
    conn.commit()
    return job_svc.get_job(conn, job_id)


def pre_demold_gate_for_next(
    conn: sqlite3.Connection, mold_id: int, operator: str
) -> None:
    """脱模未点检禁开下一模：检查同模具上一工单。"""
    mold = conn.execute("SELECT last_job_id FROM molds WHERE id = ?", (mold_id,)).fetchone()
    if not mold or not mold["last_job_id"]:
        return
    prev = conn.execute(
        "SELECT demold_checked, status FROM casting_jobs WHERE id = ?",
        (mold["last_job_id"],),
    ).fetchone()
    if not prev:
        return
    if prev["status"] == JOB_STATUS_DEMOLD and not int(prev["demold_checked"]):
        raise RuleError("脱模未点检禁开下一模")