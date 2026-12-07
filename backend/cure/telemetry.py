"""固化房温控读数旁路（只读估算，不驱动写入）。"""
from __future__ import annotations

import sqlite3
from typing import Any

from backend import validators as vld
from backend.cure.bays import bay_detail
from backend.rules import RuleError


def reading_for_bay(conn: sqlite3.Connection, bay_id: int) -> dict[str, Any]:
    bay = bay_detail(conn, bay_id)
    if not int(bay["probe_ok"]):
        raise RuleError("温控探头断线，读数无效")
    target = float(bay["target_c"])
    vld.check_cure_temperature(target)
    # 演示：用目标温度加减小幅偏移模拟实时曲线
    offset = (bay_id % 3) * 0.4
    return {
        "bay_id": bay_id,
        "bay_code": bay["bay_code"],
        "probe_ok": True,
        "target_c": target,
        "live_c": round(target + offset - 0.5, 2),
        "status": bay["status"],
    }


def all_live(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT id FROM cure_bays ORDER BY id").fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        try:
            out.append(reading_for_bay(conn, int(r["id"])))
        except RuleError:
            bay = bay_detail(conn, int(r["id"]))
            out.append(
                {
                    "bay_id": r["id"],
                    "bay_code": bay["bay_code"],
                    "probe_ok": False,
                    "target_c": bay["target_c"],
                    "live_c": None,
                    "status": bay["status"],
                }
            )
    return out