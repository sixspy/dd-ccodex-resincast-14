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
    conn: sqlite3.Connection,
    pail_id: int,
    used_kg: float,
    operator: str,
    *,
    commit: bool = True,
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
    if commit:
        conn.commit()
    return get_pail(conn, pail_id)


def credit_return(
    conn: sqlite3.Connection,
    pail_id: int,
    return_kg: float,
    operator: str,
    *,
    job_id: int = 0,
    ref: str = "",
    commit: bool = True,
) -> dict[str, Any]:
    """余料刮净回桶：把回称克数折算 kg 加回料桶库存。"""
    returned = require_positive(return_kg, "回桶量须为正")
    pail = get_pail(conn, pail_id)
    new_remain = round(float(pail["remain_kg"]) + returned, 3)
    status = "在库" if new_remain > 0.05 else pail["status"]
    conn.execute(
        "UPDATE resin_pails SET remain_kg = ?, status = ? WHERE id = ?",
        (new_remain, status, pail_id),
    )
    ref_text = f"（{ref}）" if ref else ""
    conn.execute(
        """
        INSERT INTO pour_events (job_id, event_type, detail, recorded_at, operator)
        VALUES (?, '余料回桶', ?, ?, ?)
        """,
        (
            job_id,
            f"桶 {pail['pail_code']} 余料盆刮净回称 {returned * 1000:g}g "
            f"回桶 +{returned:.3f}kg{ref_text}",
            utc_now(),
            operator,
        ),
    )
    if commit:
        conn.commit()
    return get_pail(conn, pail_id)


def settle_weigh_pen(
    conn: sqlite3.Connection,
    pail_id: int,
    *,
    pour_g: float,
    return_g: float,
    operator: str,
    ref: str,
    job_id: int,
    commit: bool = False,
) -> dict[str, Any]:
    """resincast-14 同笔库存结算（与笔台账、工单两栏同一事务）。

    浇出克数离桶（扣 pour_g/1000 kg），刮净余料回称克数回桶
    （加 return_g/1000 kg），净减 (pour_g - return_g)/1000 kg。
    """
    pw = require_positive(pour_g, "浇注重量须为正")
    rw = require_positive(return_g, "余料回称重量须为正")
    if rw > pw + 0.5:
        raise RuleError("余料回称大于浇出，质量平衡不咬合")
    pail = get_pail(conn, pail_id)
    remain = float(pail["remain_kg"])
    net_kg = round((pw - rw) / 1000.0, 6)
    if net_kg > remain + 0.001:
        raise RuleError("料桶余量不足，无法完成同笔浇扣与回桶")
    new_remain = round(remain - pw / 1000.0 + rw / 1000.0, 3)
    status = "用尽" if new_remain <= 0.05 else (
        "在库" if pail["status"] == "用尽" else pail["status"]
    )
    conn.execute(
        "UPDATE resin_pails SET remain_kg = ?, status = ? WHERE id = ?",
        (new_remain, status, pail_id),
    )
    now = utc_now()
    conn.execute(
        """
        INSERT INTO pour_events (job_id, event_type, detail, recorded_at, operator)
        VALUES (?, '浇出扣桶', ?, ?, ?)
        """,
        (
            job_id,
            f"{ref} 浇出 {pw:g}g 离桶（扣 {pw / 1000:.3f}kg，桶 {pail['pail_code']}）",
            now,
            operator,
        ),
    )
    conn.execute(
        """
        INSERT INTO pour_events (job_id, event_type, detail, recorded_at, operator)
        VALUES (?, '余料回桶', ?, ?, ?)
        """,
        (
            job_id,
            f"{ref} 余料盆刮净回称 {rw:g}g 回桶（+{rw / 1000:.3f}kg，桶 {pail['pail_code']}）",
            now,
            operator,
        ),
    )
    if commit:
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