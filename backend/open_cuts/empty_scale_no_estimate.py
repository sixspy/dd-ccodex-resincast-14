"""开切空桩：称重空读禁用估算树脂顶替"""
from __future__ import annotations

from backend.open_cuts import register


@register("empty_scale_no_estimate")
def enforce_stub(ctx: dict) -> None:
    """现状：规则未落地，仅保留占位与题面锚点。"""
    return None


def describe() -> str:
    return "称重空读禁用估算树脂顶替"
