"""树脂料桶库存、配方绑定与扣减。"""
from __future__ import annotations

import sqlite3
from typing import Any

from backend.db import row_to_dict, utc_now
from backend.rules import RuleError, require_positive


def list_pails(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT p.*, r.recipe_code, r.resin_type
        FROM resin_pails p
        JOIN resin_recipes r ON r.id = p.recipe_id
        ORDER BY p.pail_code
        """
    ).fetchall()
    return [row_to_dict(r) for r in rows]  # type: ignore[misc]


def get_pail(conn: sqlite3.Connection, pail_id: int) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT p.*, r.recipe_code
        FROM resin_pails p
        JOIN resin_recipes r ON r.id = p.recipe_id
        WHERE p.id = ?
        """,
        (pail_id,),
    ).fetchone()
    if not row:
        raise RuleError("料桶不存在")
    return row_to_dict(row)  # type: ignore[return-value]


def deduct_remain(
    conn: sqlite3.Connection, pail_id: int, used_kg: float, operator: str
) -> dict[str, Any]:
    used = require_positive(used_kg, "扣减量须为正")
    pail = get_pail(conn, pail_id)
    remain = float(pail["remain_kg"])
    if used > remain + 0.001:
        raise RuleError("料桶余量不足")
    new_remain = round(remain - used, 3)
    status = "用尽" if new_remain <= 0.05 else pail["status"]
    conn.execute(
        """
        UPDATE resin_pails
        SET remain_kg = ?, status = ?
        WHERE id = ?
        """,
        (new_remain, status, pail_id),
    )
    conn.execute(
        """
        INSERT INTO pour_events (job_id, event_type, detail, recorded_at, operator)
        VALUES (0, '料桶扣减', ?, ?, ?)
        """,
        (f"桶 {pail['pail_code']} 扣 {used}kg", utc_now(), operator),
    )
    conn.commit()
    return get_pail(conn, pail_id)


def bind_pail_recipe(
    conn: sqlite3.Connection, pail_id: int, recipe_id: int
) -> dict[str, Any]:
    recipe = conn.execute(
        "SELECT id FROM resin_recipes WHERE id = ?", (recipe_id,)
    ).fetchone()
    if not recipe:
        raise RuleError("配方不存在")
    pail = get_pail(conn, pail_id)
    if int(pail["recipe_id"]) != int(recipe_id):
        raise RuleError("料桶号与配方绑定不符，禁止错源领用")
    return pail


def list_recipes(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute("SELECT * FROM resin_recipes ORDER BY recipe_code").fetchall()
    return [row_to_dict(r) for r in rows]  # type: ignore[misc]