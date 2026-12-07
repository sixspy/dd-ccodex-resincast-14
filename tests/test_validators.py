"""校验器单元测。"""
from __future__ import annotations

import pytest

from backend import validators as vld
from backend.rules import RuleError


def test_vacuum_gate():
    assert vld.check_vacuum_reading(90) == 90
    with pytest.raises(RuleError):
        vld.check_vacuum_reading(80)


def test_job_code_prefix():
    assert vld.lint_job_code("RC-251201-99").startswith("RC-")
    with pytest.raises(RuleError):
        vld.lint_job_code("bad")