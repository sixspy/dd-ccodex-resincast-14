"""开切空桩：双路抢固化房位"""
from __future__ import annotations

from backend.open_cuts import register


@register("dual_lane_bay_race")
def enforce_stub(ctx: dict) -> None:
    """现状：规则未落地，仅保留占位与题面锚点。"""
    return None


def describe() -> str:
    return "双路抢固化房位"
