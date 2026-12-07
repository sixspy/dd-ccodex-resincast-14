"""字段级校验与行业阈值（浇注/固化共用）。"""
from __future__ import annotations

from backend.rules import RuleError

VACUUM_HARD_MIN_KPA = 85.0
VACUUM_SOFT_WARN_KPA = 88.0
POUR_WEIGHT_MIN_G = 50.0
POUR_WEIGHT_MAX_G = 25000.0
HARDNESS_MIN_HB = 65.0
HARDNESS_MAX_HB = 95.0
CURE_TEMP_MIN_C = 35.0
CURE_TEMP_MAX_C = 55.0


def check_vacuum_reading(kpa: float) -> float:
    if kpa <= 0:
        raise RuleError("真空读数无效")
    if kpa < VACUUM_HARD_MIN_KPA:
        raise RuleError("真空未达线禁开浇注")
    return kpa


def check_pour_weight(grams: float) -> float:
    if grams < POUR_WEIGHT_MIN_G:
        raise RuleError("浇注重量低于量程下限")
    if grams > POUR_WEIGHT_MAX_G:
        raise RuleError("浇注重量超过模具额定")
    return grams


def check_return_weight(grams: float) -> float:
    """刮净余料回称重量：必须为正且不超过同一台秤量程。"""
    if grams is None or float(grams) <= 0:
        raise RuleError("余料回称重量须为正")
    g = float(grams)
    if g > POUR_WEIGHT_MAX_G:
        raise RuleError("余料回称重量超过秤量程")
    return g


def check_hardness(hb: float) -> float:
    if hb < HARDNESS_MIN_HB or hb > HARDNESS_MAX_HB:
        raise RuleError("硬度读数超出工艺窗口")
    return hb


def check_cure_temperature(c: float) -> float:
    if c < CURE_TEMP_MIN_C or c > CURE_TEMP_MAX_C:
        raise RuleError("固化温度设定异常")
    return c


def lint_job_code(code: str) -> str:
    c = code.strip().upper()
    if len(c) < 6:
        raise RuleError("工单号过短")
    if not c.startswith("RC-"):
        raise RuleError("工单号须以 RC- 开头")
    return c


def lint_lane(lane: str) -> str:
    l = lane.strip().upper()
    if l not in ("A", "B", "C"):
        raise RuleError("车道须为 A/B/C")
    return l


def lint_sample_code(code: str) -> str:
    s = code.strip().upper()
    if not s.startswith("HB-"):
        raise RuleError("硬度样号须以 HB- 开头")
    return s