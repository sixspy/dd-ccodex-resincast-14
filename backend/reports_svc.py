"""班组报表与汇总导出（只读）。"""
from __future__ import annotations

import sqlite3
from typing import Any

from backend.casting import jobs as job_svc
from backend import weighing


def daily_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    buckets = job_svc.metrics_buckets(conn)
    trials = conn.execute(
        "SELECT COUNT(*) FROM casting_jobs WHERE is_trial = 1"
    ).fetchone()[0]
    scrap = conn.execute(
        "SELECT COUNT(*) FROM casting_jobs WHERE status IN ('整模报废','影子隔离')"
    ).fetchone()[0]
    return {
        "buckets": buckets,
        "trial_jobs": int(trials),
        "scrap_or_shadow": int(scrap),
        # resincast-14：已浇完只认同笔对齐正式笔；分笔/影子差重不计
        "poured_complete": weighing.poured_complete_count(conn),
        "weigh_unaligned": weighing.weigh_unaligned_count(conn),
    }


def mold_utilization(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT m.mold_code, m.status, COUNT(c.id) AS claim_count
        FROM molds m
        LEFT JOIN mold_claims c ON c.mold_id = m.id
        GROUP BY m.id
        ORDER BY claim_count DESC
        """
    ).fetchall()
    return [{k: r[k] for k in r.keys()} for r in rows]


def pail_turnover(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT pail_code, gross_kg, remain_kg,
               ROUND(100.0 * remain_kg / gross_kg, 1) AS remain_pct
        FROM resin_pails
        ORDER BY remain_pct ASC
        """
    ).fetchall()
    return [{k: r[k] for k in r.keys()} for r in rows]


def bay_heatmap(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT bay_code, zone, status, probe_ok, target_c
        FROM cure_bays ORDER BY zone, bay_code
        """
    ).fetchall()
    out = []
    for r in rows:
        row = {k: r[k] for k in r.keys()}
        row["heat"] = 1.0 if r["status"] == "固化中" else 0.2
        if not int(r["probe_ok"]):
            row["heat"] = 0.0
        out.append(row)
    return out


def compose_shift_report(conn: sqlite3.Connection) -> dict[str, Any]:
    return {
        "summary": daily_summary(conn),
        "molds": mold_utilization(conn),
        "pails": pail_turnover(conn),
        "bays": bay_heatmap(conn),
        "weigh": weighing.reconciliation(conn),
    }
