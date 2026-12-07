"""开切空桩：试铸件被库页标成量产合格"""
from __future__ import annotations

from backend.open_cuts import register


@register("trial_batch_retail_tag")
def enforce_stub(ctx: dict) -> None:
    """现状：规则未落地，仅保留占位与题面锚点。"""
    return None


def describe() -> str:
    return "试铸件被库页标成量产合格"
