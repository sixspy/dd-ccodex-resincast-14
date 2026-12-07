"""运行配置与环境变量。"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "data" / "resincast.sqlite3"
FIXTURES = ROOT / "fixtures" / "seed.json"


def db_path() -> Path:
    raw = os.environ.get("RESINCAST_DB")
    return Path(raw) if raw else DEFAULT_DB


def static_root() -> Path:
    raw = os.environ.get("RESINCAST_STATIC")
    return Path(raw) if raw else ROOT / "frontend"


APP_TITLE = "树脂冷铸模具台"
APP_VERSION = "1.0.0"
LOGIN_DEMO_USER = "cast01"
LOGIN_DEMO_PASS = "cast01"

JOB_STATUS_POURING = "在浇注"
JOB_STATUS_CURING = "固化中"
JOB_STATUS_DEMOLD = "待脱模"
JOB_STATUS_RELEASE = "合格待出"
JOB_STATUS_DRAFT = "待开浇注"
JOB_STATUS_SCRAP = "整模报废"
JOB_STATUS_SHADOW = "影子隔离"

ALL_JOB_STATUSES = (
    JOB_STATUS_DRAFT,
    JOB_STATUS_POURING,
    JOB_STATUS_CURING,
    JOB_STATUS_DEMOLD,
    JOB_STATUS_RELEASE,
    JOB_STATUS_SCRAP,
    JOB_STATUS_SHADOW,
)