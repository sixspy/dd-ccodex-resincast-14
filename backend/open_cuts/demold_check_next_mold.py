"""开切空桩：脱模未点检禁开下一模"""
from __future__ import annotations

from backend.open_cuts import register


@register("demold_check_next_mold")
def enforce_stub(ctx: dict) -> None:
    """现状：规则未落地，仅保留占位与题面锚点。"""
    return None


def describe() -> str:
    return "脱模未点检禁开下一模"
