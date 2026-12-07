"""resincast-14 同笔对齐核心：浇注重量与余料回称须同笔对齐。

正确性口径只认一种落法：

* 一张工单的一次刮净称重 = 一支「笔」（``weigh_pens``，status=aligned），
  笔内同时承载浇出克数 ``pour_weight_g`` 与刮净余料回称克数
  ``return_weight_g``，两数绑定同一 ``job_id``；
* 浇出 / 回称两路可以先各写分笔流水（``weigh_lane_notes``），
  未咬合的差额只进 ``shadow_diff_weights`` 影子差重条；
  升正之前工单正式两栏（``casting_jobs.pour_weight_g / return_weight_g``）
  不得被任何一路单边修改；
* 分笔写入永远不算对齐；报表 / 指标台 / 页面只认 aligned 笔。

甲写法（``actions_svc.record_same_pen_weigh``）：两数同事务直落，
对不齐整包回滚；乙写法（``record_weigh_lane`` + ``promote_yi_pen``）：
分笔 → 影子差重 → 原子升正。两种写法共用本模块的咬合校验与读模型。
"""
from __future__ import annotations

import json
import secrets
import sqlite3
from typing import Any

from backend.db import row_to_dict, utc_now
from backend.rules import RuleError, require_positive
from backend import validators as vld

LANE_POUR = "pour"
LANE_RETURN = "return"
LANES = (LANE_POUR, LANE_RETURN)

MODE_JIA = "jia"
MODE_YI = "yi"
STATUS_ALIGNED = "aligned"

NOTE_SEPARATE = "separate"
NOTE_PAIRED = "paired"

SHADOW_AWAIT = "await_pair"
SHADOW_READY = "ready"
SHADOW_PROMOTED = "promoted"
ACTIVE_SHADOW_STATES = (SHADOW_AWAIT, SHADOW_READY)

# 秤读数舍入容差（克）
BITE_TOL_G = 0.5


# ---------------------------------------------------------------------------
# 咬合口径
# ---------------------------------------------------------------------------


def check_bite(
    pour_weight_g: float | None,
    return_weight_g: float | None,
    *,
    basin_scraped: bool = True,
) -> float:
    """校验浇出/回称两数是否同笔咬合，返回轧差净耗 ``P - R``（克）。

    任一条件不满足都抛 :class:`RuleError`，由调用方决定整包打回或留影子。
    """
    if pour_weight_g is None or return_weight_g is None:
        raise RuleError(
            "同笔记账须同时包含浇出克数与刮净余料回称克数，少一边不算齐"
        )
    if not basin_scraped:
        raise RuleError(
            "余料盆须刮净再回称：刮下来的克数跟浇出用的是同一支笔，"
            "未确认刮净不得回称入账"
        )
    p = vld.check_pour_weight(require_positive(pour_weight_g, "浇注重量须为正"))
    r = vld.check_return_weight(require_positive(return_weight_g, "余料回称重量须为正"))
    if r > p + BITE_TOL_G:
        raise RuleError(
            f"两数对不齐：余料刮净回称 {r:g}g 大于浇出 {p:g}g，"
            "差额无法同笔咬合，整包打回"
        )
    diff = round(p - r, 3)
    if diff <= 0:
        raise RuleError("两数对不齐：浇出与回称轧差非正，同笔对账不成立")
    return diff


def gen_pen_code(job_code: str | int, mode: str) -> str:
    return f"PEN-{mode.upper()}-{job_code}-{secrets.token_hex(3).upper()}"


def gen_note_code(job_id: int, lane: str) -> str:
    return f"LANE-J{job_id}-{lane.upper()}-{secrets.token_hex(3).upper()}"


# ---------------------------------------------------------------------------
# 写入
# ---------------------------------------------------------------------------


def insert_aligned_pen(
    conn: sqlite3.Connection,
    *,
    job_id: int,
    pail_id: int | None,
    mode: str,
    pour_g: float,
    return_g: float,
    basin_scraped: bool,
    diff_g: float,
    lane_note_ids: list[int] | None = None,
    operator: str = "",
    pen_code: str | None = None,
) -> dict[str, Any]:
    now = utc_now()
    code = pen_code or gen_pen_code(f"J{job_id}", mode)
    cur = conn.execute(
        """
        INSERT INTO weigh_pens
        (pen_code, job_id, pail_id, mode, status, pour_weight_g, return_weight_g,
         basin_scraped, diff_g, lane_note_ids, operator, created_at, aligned_at)
        VALUES (?, ?, ?, ?, 'aligned', ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            code,
            job_id,
            pail_id,
            mode,
            float(pour_g),
            float(return_g),
            1 if basin_scraped else 0,
            float(diff_g),
            json.dumps(lane_note_ids or [], ensure_ascii=False),
            operator,
            now,
            now,
        ),
    )
    row = conn.execute(
        "SELECT * FROM weigh_pens WHERE id = ?", (cur.lastrowid,)
    ).fetchone()
    return row_to_dict(row)  # type: ignore[return-value]


def insert_lane_note(
    conn: sqlite3.Connection,
    *,
    job_id: int,
    lane: str,
    weight_g: float,
    basin_scraped: bool,
    operator: str = "",
    note_code: str | None = None,
) -> dict[str, Any]:
    code = note_code or gen_note_code(job_id, lane)
    now = utc_now()
    cur = conn.execute(
        """
        INSERT INTO weigh_lane_notes
        (note_code, job_id, lane, weight_g, basin_scraped, status, pen_id,
         operator, created_at, paired_at)
        VALUES (?, ?, ?, ?, ?, 'separate', NULL, ?, ?, '')
        """,
        (
            code,
            job_id,
            lane,
            float(weight_g),
            1 if basin_scraped else 0,
            operator,
            now,
        ),
    )
    row = conn.execute(
        "SELECT * FROM weigh_lane_notes WHERE id = ?", (cur.lastrowid,)
    ).fetchone()
    return row_to_dict(row)  # type: ignore[return-value]


def latest_lane_note(
    conn: sqlite3.Connection, job_id: int, lane: str
) -> dict[str, Any] | None:
    row = conn.execute(
        """
        SELECT * FROM weigh_lane_notes
        WHERE job_id = ? AND lane = ?
        ORDER BY id DESC LIMIT 1
        """,
        (job_id, lane),
    ).fetchone()
    return row_to_dict(row)


def latest_lane_pair(conn: sqlite3.Connection, job_id: int) -> dict[str, dict[str, Any] | None]:
    return {
        LANE_POUR: latest_lane_note(conn, job_id, LANE_POUR),
        LANE_RETURN: latest_lane_note(conn, job_id, LANE_RETURN),
    }


def get_active_shadow(conn: sqlite3.Connection, job_id: int) -> dict[str, Any] | None:
    """返回仍待咬合/可升正的影子差重条；已升正（promoted）返回 None。"""
    row = conn.execute(
        """
        SELECT * FROM shadow_diff_weights
        WHERE job_id = ? AND state IN (?, ?)
        """,
        (job_id, SHADOW_AWAIT, SHADOW_READY),
    ).fetchone()
    return row_to_dict(row)


def refresh_shadow_from_lanes(
    conn: sqlite3.Connection, job_id: int, *, operator: str = ""
) -> dict[str, Any]:
    """按当前两路分笔刷新该工单唯一的影子差重条（不碰正式两栏）。"""
    pair = latest_lane_pair(conn, job_id)
    pour_note = pair[LANE_POUR]
    ret_note = pair[LANE_RETURN]
    p = float(pour_note["weight_g"]) if pour_note else 0.0
    r = float(ret_note["weight_g"]) if ret_note else 0.0
    now = utc_now()

    state = SHADOW_AWAIT
    if pour_note and ret_note:
        try:
            diff = check_bite(
                p, r, basin_scraped=bool(int(ret_note["basin_scraped"]))
            )
            state = SHADOW_READY
            diff_val = diff
            reason = (
                f"浇出 {p:g}g 与刮净回称 {r:g}g 已咬合，轧差净耗 {diff:g}g，"
                "待原子升正"
            )
        except RuleError as exc:
            state = SHADOW_AWAIT
            diff_val = round(p - r, 3)
            reason = str(exc)
    elif pour_note:
        diff_val = p
        reason = f"仅浇出一路 {p:g}g 落账，缺刮净余料回称；差额 {p:g}g 只进影子差重条"
    else:
        diff_val = round(-r, 3)
        reason = f"仅余料回称一路 {r:g}g 落账，缺浇出克数；差额只进影子差重条"

    conn.execute(
        """
        INSERT INTO shadow_diff_weights
        (job_id, pour_weight_g, return_weight_g, diff_g, state, reason,
         lane_pour_note_id, lane_return_note_id, pen_id, operator, created_at, updated_at)
        VALUES (?,?,?,?,?,?,?,?,NULL,?,?,?)
        ON CONFLICT(job_id) DO UPDATE SET
          pour_weight_g = excluded.pour_weight_g,
          return_weight_g = excluded.return_weight_g,
          diff_g = excluded.diff_g,
          state = excluded.state,
          reason = excluded.reason,
          lane_pour_note_id = excluded.lane_pour_note_id,
          lane_return_note_id = excluded.lane_return_note_id,
          updated_at = excluded.updated_at
        """,
        (
            job_id,
            p,
            r,
            diff_val,
            state,
            reason,
            int(pour_note["id"]) if pour_note else None,
            int(ret_note["id"]) if ret_note else None,
            operator,
            now,
            now,
        ),
    )
    shadow = get_active_shadow(conn, job_id)
    assert shadow is not None
    return shadow


def mark_lanes_paired(conn: sqlite3.Connection, job_id: int, pen_id: int) -> None:
    conn.execute(
        """
        UPDATE weigh_lane_notes
        SET status = ?, pen_id = ?, paired_at = ?
        WHERE job_id = ? AND status = ?
        """,
        (NOTE_PAIRED, pen_id, utc_now(), job_id, NOTE_SEPARATE),
    )


def mark_shadow_promoted(conn: sqlite3.Connection, job_id: int, pen_id: int) -> None:
    conn.execute(
        """
        UPDATE shadow_diff_weights
        SET state = ?, pen_id = ?, updated_at = ?
        WHERE job_id = ?
        """,
        (SHADOW_PROMOTED, pen_id, utc_now(), job_id),
    )


# ---------------------------------------------------------------------------
# 读模型 / 对账
# ---------------------------------------------------------------------------


def job_alignment(conn: sqlite3.Connection, job_id: int) -> dict[str, Any]:
    """工单两栏的同笔对齐读模型（工单页 / 详情 / 门禁共用）。"""
    pen_row = conn.execute(
        """
        SELECT * FROM weigh_pens
        WHERE job_id = ? AND status = ?
        ORDER BY id DESC LIMIT 1
        """,
        (job_id, STATUS_ALIGNED),
    ).fetchone()
    lanes = latest_lane_pair(conn, job_id)
    shadow = get_active_shadow(conn, job_id)

    if pen_row is not None:
        pen = row_to_dict(pen_row)
        return {
            "aligned": True,
            "state": "aligned",
            "reason": "浇出克数与刮净余料回称克数已在同一笔对齐入账",
            "pen": pen,
            "pen_code": pen["pen_code"],
            "pour_weight_g": float(pen["pour_weight_g"]),
            "return_weight_g": float(pen["return_weight_g"]),
            "diff_g": float(pen["diff_g"]),
            "mode": pen["mode"],
            "aligned_at": pen["aligned_at"],
            "lanes": lanes,
            "shadow": None,
            "can_pair": False,
        }

    has_pour = lanes[LANE_POUR] is not None
    has_return = lanes[LANE_RETURN] is not None
    if shadow is not None:
        state = "shadow"
        reason = shadow["reason"] or "差额挂在影子差重条，尚未同笔升正"
        diff_g = float(shadow["diff_g"])
    elif has_pour or has_return:
        state = "split"
        reason = "浇出与回称分笔落账，未经同笔对齐，分笔不算齐"
        diff_g = None
    else:
        state = "none"
        reason = "该工单尚无同笔称重记录"
        diff_g = None

    return {
        "aligned": False,
        "state": state,
        "reason": reason,
        "pen": None,
        "pen_code": None,
        "pour_weight_g": float(lanes[LANE_POUR]["weight_g"]) if has_pour else None,
        "return_weight_g": float(lanes[LANE_RETURN]["weight_g"]) if has_return else None,
        "diff_g": diff_g,
        "mode": None,
        "aligned_at": "",
        "lanes": lanes,
        "shadow": row_to_dict(shadow) if shadow is not None else None,
        "can_pair": bool(has_pour and has_return),
    }


def annotate_jobs(
    conn: sqlite3.Connection, jobs: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    for job in jobs:
        job["weigh"] = job_alignment(conn, int(job["id"]))
    return jobs


def assert_job_aligned(conn: sqlite3.Connection, job_id: int) -> dict[str, Any]:
    align = job_alignment(conn, job_id)
    if not align["aligned"]:
        raise RuleError(
            "浇注重量与余料回称未同笔对齐：分笔/影子差重不得转入固化、"
            "不得计入已浇完，硬度合格也不得掩盖"
        )
    return align


def poured_complete_count(conn: sqlite3.Connection) -> int:
    """报表/指标台口径：只有 aligned 同笔才算「已浇完」。"""
    return int(
        conn.execute(
            "SELECT COUNT(DISTINCT job_id) FROM weigh_pens WHERE status = ?",
            (STATUS_ALIGNED,),
        ).fetchone()[0]
    )


def weigh_unaligned_count(conn: sqlite3.Connection) -> int:
    """存在分笔流水或活跃影子差重、但没有任何 aligned 笔的工单数。"""
    return int(
        conn.execute(
            """
            SELECT COUNT(DISTINCT job_id) FROM (
              SELECT job_id FROM shadow_diff_weights WHERE state IN (?, ?)
              UNION
              SELECT job_id FROM weigh_lane_notes WHERE status = ?
            )
            WHERE job_id NOT IN (
              SELECT job_id FROM weigh_pens WHERE status = ?
            )
            """,
            (SHADOW_AWAIT, SHADOW_READY, NOTE_SEPARATE, STATUS_ALIGNED),
        ).fetchone()[0]
    )


def reconciliation(conn: sqlite3.Connection) -> dict[str, Any]:
    """料桶页对账读模型：正式同笔 vs 影子差重条 vs 分笔流水。"""
    pen_rows = conn.execute(
        """
        SELECT wp.*, j.job_code, p.pail_code
        FROM weigh_pens wp
        JOIN casting_jobs j ON j.id = wp.job_id
        LEFT JOIN resin_pails p ON p.id = wp.pail_id
        ORDER BY wp.id DESC
        """
    ).fetchall()
    pens: list[dict[str, Any]] = []
    for r in pen_rows:
        row = row_to_dict(r)
        row["status"] = STATUS_ALIGNED
        row["return_posted"] = True
        row["label"] = "同笔对齐·浇出已扣桶，刮净余料已回称入账（同一笔）"
        pens.append(row)

    shadow_rows = conn.execute(
        """
        SELECT s.*, j.job_code
        FROM shadow_diff_weights s
        JOIN casting_jobs j ON j.id = s.job_id
        WHERE s.state IN (?, ?)
        ORDER BY s.id DESC
        """,
        (SHADOW_AWAIT, SHADOW_READY),
    ).fetchall()
    shadows: list[dict[str, Any]] = []
    for r in shadow_rows:
        row = row_to_dict(r)
        # 页面对账只认这一个状态分流：影子绝不是「已回称入账」
        row["status"] = "shadow"
        row["return_posted"] = False
        row["label"] = "影子差重·待咬合（未回称入账）"
        shadows.append(row)

    lane_rows = conn.execute(
        """
        SELECT n.*, j.job_code
        FROM weigh_lane_notes n
        JOIN casting_jobs j ON j.id = n.job_id
        ORDER BY n.id DESC
        LIMIT 200
        """
    ).fetchall()
    lanes = [row_to_dict(r) for r in lane_rows]

    return {
        "pens": pens,
        "shadows": shadows,
        "lanes": lanes,
        "counts": {
            "pens": len(pens),
            "shadows": len(shadows),
            "separate_lanes": sum(1 for n in lanes if n["status"] == NOTE_SEPARATE),
            "poured_complete_jobs": poured_complete_count(conn),
            "unaligned_jobs": weigh_unaligned_count(conn),
        },
    }
