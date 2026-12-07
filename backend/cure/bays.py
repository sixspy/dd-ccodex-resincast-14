"""固化房位占用、探头状态与计时。"""
from __future__ import annotations

import sqlite3
from typing import Any

from backend.config import JOB_STATUS_CURING
from backend.db import row_to_dict, utc_now
from backend.rules import RuleError


def list_bays(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT b.*, j.job_code
        FROM cure_bays b
        LEFT JOIN casting_jobs j ON j.id = b.current_job_id
        ORDER BY b.bay_code
        """
    ).fetchall()
    return [row_to_dict(r) for r in rows]  # type: ignore[misc]


def bay_detail(conn: sqlite3.Connection, bay_id: int) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM cure_bays WHERE id = ?", (bay_id,)).fetchone()
    if not row:
        raise RuleError("固化房位不存在")
    return row_to_dict(row)  # type: ignore[return-value]


def assign_job_to_bay(
    conn: sqlite3.Connection,
    *,
    bay_id: int,
    job_id: int,
    operator: str,
    lane: str = "A",
) -> dict[str, Any]:
    bay = bay_detail(conn, bay_id)
    if bay["status"] != "空闲" or bay.get("current_job_id"):
        raise RuleError("固化房位已被占用")
    if not int(bay["probe_ok"]):
        raise RuleError("温控探头异常，禁止开固化计时")
    job_row = conn.execute(
        "SELECT * FROM casting_jobs WHERE id = ?", (job_id,)
    ).fetchone()
    if not job_row:
        raise RuleError("工单不存在")
    job = row_to_dict(job_row)
    if job["status"] != JOB_STATUS_CURING:
        raise RuleError("工单须先进入固化中状态")
    race = conn.execute(
        """
        SELECT id FROM cure_bays
        WHERE current_job_id = ? AND id <> ?
        """,
        (job_id, bay_id),
    ).fetchone()
    if race:
        raise RuleError("同工单已在另一固化房位计时")
    now = utc_now()
    conn.execute(
        "UPDATE cure_bays SET status = '固化中', current_job_id = ? WHERE id = ?",
        (job_id, bay_id),
    )
    conn.execute(
        "UPDATE casting_jobs SET bay_id = ?, updated_at = ?, operator = ? WHERE id = ?",
        (bay_id, now, operator, job_id),
    )
    conn.execute(
        """
        INSERT INTO pour_events (job_id, event_type, detail, recorded_at, operator)
        VALUES (?, '固化入房', ?, ?, ?)
        """,
        (job_id, f"房位 {bay['bay_code']} 车道 {lane}", now, operator),
    )
    conn.commit()
    return bay_detail(conn, bay_id)


def release_bay(conn: sqlite3.Connection, bay_id: int, operator: str) -> dict[str, Any]:
    bay = bay_detail(conn, bay_id)
    conn.execute(
        "UPDATE cure_bays SET status = '空闲', current_job_id = NULL WHERE id = ?",
        (bay_id,),
    )
    if bay.get("current_job_id"):
        conn.execute(
            """
            INSERT INTO pour_events (job_id, event_type, detail, recorded_at, operator)
            VALUES (?, '固化出房', ?, ?, ?)
            """,
            (bay["current_job_id"], f"释放房位 {bay['bay_code']}", utc_now(), operator),
        )
    conn.commit()
    return bay_detail(conn, bay_id)