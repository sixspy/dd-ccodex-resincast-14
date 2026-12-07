"""硬度样采集、结果回填与放行戳。"""
from __future__ import annotations

import sqlite3
from typing import Any

from backend.config import JOB_STATUS_DEMOLD, JOB_STATUS_RELEASE
from backend.db import row_to_dict, utc_now
from backend.rules import RuleError, require_non_empty, require_positive
from backend import validators as vld
from backend import weighing


def list_samples(
    conn: sqlite3.Connection, job_id: int | None = None
) -> list[dict[str, Any]]:
    if job_id:
        rows = conn.execute(
            """
            SELECT s.*, j.job_code
            FROM hardness_samples s
            JOIN casting_jobs j ON j.id = s.job_id
            WHERE s.job_id = ?
            ORDER BY s.id DESC
            """,
            (job_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT s.*, j.job_code
            FROM hardness_samples s
            JOIN casting_jobs j ON j.id = s.job_id
            ORDER BY s.id DESC
            LIMIT 120
            """
        ).fetchall()
    return [row_to_dict(r) for r in rows]  # type: ignore[misc]


def take_sample(
    conn: sqlite3.Connection,
    *,
    sample_code: str,
    job_id: int,
    operator: str,
) -> dict[str, Any]:
    code = vld.lint_sample_code(require_non_empty(sample_code, "样号不能为空"))
    job = conn.execute(
        "SELECT * FROM casting_jobs WHERE id = ?", (job_id,)
    ).fetchone()
    if not job:
        raise RuleError("工单不存在")
    dup = conn.execute(
        "SELECT id FROM hardness_samples WHERE sample_code = ?", (code,)
    ).fetchone()
    if dup:
        raise RuleError("样号重复")
    now = utc_now()
    cur = conn.execute(
        """
        INSERT INTO hardness_samples
        (sample_code, job_id, taken_at, operator, result)
        VALUES (?,?,?,?, '待检')
        """,
        (code, job_id, now, operator),
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM hardness_samples WHERE id = ?", (cur.lastrowid,)
    ).fetchone()
    return row_to_dict(row)  # type: ignore[return-value]


def record_result(
    conn: sqlite3.Connection,
    *,
    sample_id: int,
    shored_hb: float,
    passed: bool,
    operator: str,
) -> dict[str, Any]:
    hb = vld.check_hardness(require_positive(shored_hb, "硬度读数须为正"))
    row = conn.execute(
        "SELECT * FROM hardness_samples WHERE id = ?", (sample_id,)
    ).fetchone()
    if not row:
        raise RuleError("硬度样不存在")
    result = "合格" if passed else "不合格"
    now = utc_now()
    conn.execute(
        """
        UPDATE hardness_samples
        SET shored_hb = ?, result = ?, resulted_at = ?, operator = ?
        WHERE id = ?
        """,
        (hb, result, now, operator, sample_id),
    )
    conn.commit()
    return row_to_dict(
        conn.execute(
            "SELECT * FROM hardness_samples WHERE id = ?", (sample_id,)
        ).fetchone()
    )  # type: ignore[return-value]


def try_mark_release(
    conn: sqlite3.Connection, job_id: int, operator: str
) -> dict[str, Any]:
    job = conn.execute(
        "SELECT * FROM casting_jobs WHERE id = ?", (job_id,)
    ).fetchone()
    if not job:
        raise RuleError("工单不存在")
    if job["status"] != JOB_STATUS_DEMOLD:
        raise RuleError("须先进入待脱模才可盖脱模合格")
    pending = conn.execute(
        """
        SELECT COUNT(*) FROM hardness_samples
        WHERE job_id = ? AND result = '待检'
        """,
        (job_id,),
    ).fetchone()[0]
    if pending:
        raise RuleError("硬度样未全部回传，禁止盖脱模合格")
    if int(job["hardness_prefilled"]):
        raise RuleError("存在未盖章的硬度预填")
    stamp = conn.execute(
        "SELECT * FROM release_stamps WHERE job_id = ?", (job_id,)
    ).fetchone()
    if not stamp:
        conn.execute(
            "INSERT INTO release_stamps (job_id) VALUES (?)", (job_id,)
        )
        stamp = conn.execute(
            "SELECT * FROM release_stamps WHERE job_id = ?", (job_id,)
        ).fetchone()
    if not int(stamp["vacuum_stamp"]) or not int(stamp["hardness_stamp"]):
        raise RuleError("出库戳记不完整：须同时具备真空与硬度双戳")
    # resincast-14：硬度页不参与克数，但合格样不得掩盖浇出/回称分笔
    weighing.assert_job_aligned(conn, job_id)
    now = utc_now()
    conn.execute(
        """
        UPDATE casting_jobs
        SET status = ?, updated_at = ?, operator = ?
        WHERE id = ?
        """,
        (JOB_STATUS_RELEASE, now, operator, job_id),
    )
    conn.commit()
    from backend.casting import jobs as job_svc

    job_svc.append_timeline(conn, job_id, "合格待出", "脱模合格并进入待出库")
    conn.commit()
    return job_svc.get_job(conn, job_id)


def stamp_release(
    conn: sqlite3.Connection,
    job_id: int,
    *,
    vacuum: bool,
    hardness: bool,
    operator: str,
) -> dict[str, Any]:
    row = conn.execute(
        "SELECT * FROM release_stamps WHERE job_id = ?", (job_id,)
    ).fetchone()
    if not row:
        conn.execute("INSERT INTO release_stamps (job_id) VALUES (?)", (job_id,))
        row = conn.execute(
            "SELECT * FROM release_stamps WHERE job_id = ?", (job_id,)
        ).fetchone()
    now = utc_now()
    conn.execute(
        """
        UPDATE release_stamps
        SET vacuum_stamp = ?, hardness_stamp = ?, stamped_at = ?, operator = ?
        WHERE job_id = ?
        """,
        (
            1 if vacuum else int(row["vacuum_stamp"]),
            1 if hardness else int(row["hardness_stamp"]),
            now,
            operator,
            job_id,
        ),
    )
    conn.commit()
    return row_to_dict(
        conn.execute(
            "SELECT * FROM release_stamps WHERE job_id = ?", (job_id,)
        ).fetchone()
    )  # type: ignore[return-value]