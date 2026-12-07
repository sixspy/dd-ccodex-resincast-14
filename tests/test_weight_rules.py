"""称重与归档门禁。"""
from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from tests.test_smoke import _login, client  # noqa: F401


def test_weight_requires_pouring(client: TestClient):
    h = _login(client)
    r = client.post(
        "/api/jobs/draft",
        headers=h,
        json={
            "job_code": "RC-TEST-DRAFT",
            "mold_id": 1,
            "recipe_id": 1,
            "pail_id": 1,
            "is_trial": False,
        },
    )
    assert r.status_code == 200
    job_id = r.json()["job"]["id"]
    r2 = client.post(
        "/api/actions/pour-weight",
        headers=h,
        json={"job_id": job_id, "pour_weight_g": 500, "return_weight_g": 20},
    )
    assert r2.status_code == 400