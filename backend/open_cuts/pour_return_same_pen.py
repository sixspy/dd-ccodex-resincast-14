"""开切空桩：浇注重量与余料回称须同笔对齐"""
from __future__ import annotations

from backend.open_cuts import register


@register("pour_return_same_pen")
def enforce_stub(ctx: dict) -> None:
    """现状：规则未落地，仅保留占位与题面锚点。"""
    return None


def describe() -> str:
    return "浇注重量与余料回称须同笔对齐"
