"""开切空桩：错浇须整模报废或影子隔离择一"""
from __future__ import annotations

from backend.open_cuts import register


@register("wrong_pour_scrap_or_shadow")
def enforce_stub(ctx: dict) -> None:
    """现状：规则未落地，仅保留占位与题面锚点。"""
    return None


def describe() -> str:
    return "错浇须整模报废或影子隔离择一"
