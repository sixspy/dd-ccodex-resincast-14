"""开切空桩：温控探头断禁开固化计时"""
from __future__ import annotations

from backend.open_cuts import register


@register("probe_ok_before_cure_timer")
def enforce_stub(ctx: dict) -> None:
    """现状：规则未落地，仅保留占位与题面锚点。"""
    return None


def describe() -> str:
    return "温控探头断禁开固化计时"
