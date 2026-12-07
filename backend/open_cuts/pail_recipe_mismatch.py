"""开切空桩：料桶号绑错配方致错源"""
from __future__ import annotations

from backend.open_cuts import register


@register("pail_recipe_mismatch")
def enforce_stub(ctx: dict) -> None:
    """现状：规则未落地，仅保留占位与题面锚点。"""
    return None


def describe() -> str:
    return "料桶号绑错配方致错源"
