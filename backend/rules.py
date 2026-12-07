"""业务规则异常与通用校验。"""
from __future__ import annotations


class RuleError(Exception):
    """可预期门禁失败，返回 400。"""


def require_true(cond: bool, message: str) -> None:
    if not cond:
        raise RuleError(message)


def require_non_empty(value: str | None, message: str) -> str:
    if value is None or not str(value).strip():
        raise RuleError(message)
    return str(value).strip()


def require_positive(num: float | int | None, message: str) -> float:
    if num is None or float(num) <= 0:
        raise RuleError(message)
    return float(num)