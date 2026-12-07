"""开切空桩：出库缺真空加硬度双戳"""
from __future__ import annotations

from backend.open_cuts import register


@register("release_dual_stamp")
def enforce_stub(ctx: dict) -> None:
    """现状：规则未落地，仅保留占位与题面锚点。"""
    return None


def describe() -> str:
    return "出库缺真空加硬度双戳"
