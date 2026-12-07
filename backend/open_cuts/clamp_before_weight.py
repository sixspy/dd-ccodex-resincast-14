"""开切空桩：模具未合模到位禁记浇注重量"""
from __future__ import annotations

from backend.open_cuts import register


@register("clamp_before_weight")
def enforce_stub(ctx: dict) -> None:
    """现状：规则未落地，仅保留占位与题面锚点。"""
    return None


def describe() -> str:
    return "模具未合模到位禁记浇注重量"
