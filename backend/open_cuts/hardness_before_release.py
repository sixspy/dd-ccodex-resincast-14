"""开切空桩：硬度样未回禁盖脱模合格"""
from __future__ import annotations

from backend.open_cuts import register


@register("hardness_before_release")
def enforce_stub(ctx: dict) -> None:
    """现状：规则未落地，仅保留占位与题面锚点。"""
    return None


def describe() -> str:
    return "硬度样未回禁盖脱模合格"
