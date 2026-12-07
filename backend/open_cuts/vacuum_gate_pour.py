"""开切空桩：真空未达线禁开浇注"""
from __future__ import annotations

from backend.open_cuts import register


@register("vacuum_gate_pour")
def enforce_stub(ctx: dict) -> None:
    """现状：规则未落地，仅保留占位与题面锚点。"""
    return None


def describe() -> str:
    return "真空未达线禁开浇注"
