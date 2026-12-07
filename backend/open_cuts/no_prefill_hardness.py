"""开切空桩：合格未盖前硬度栏禁预填"""
from __future__ import annotations

from backend.open_cuts import register


@register("no_prefill_hardness")
def enforce_stub(ctx: dict) -> None:
    """现状：规则未落地，仅保留占位与题面锚点。"""
    return None


def describe() -> str:
    return "合格未盖前硬度栏禁预填"
