"""母仓冒烟：登录、指标、种子、门禁。"""
from __future__ import annotations

import os
import tempfile

import pytest
from fastapi.testclient import TestClient

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["RESINCAST_DB"] = _tmp.name

from backend.db import bootstrap  # noqa: E402
from backend.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    bootstrap()
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, user: str = "cast01", password: str = "cast01") -> dict:
    r = client.post("/api/login", json={"username": user, "password": password})
    assert r.status_code == 200, r.text
    return {"X-Token": r.json()["token"]}


def test_health_and_seed(client: TestClient):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["jobs"] >= 1


def test_metrics_tiles(client: TestClient):
    h = _login(client)
    r = client.get("/api/metrics/summary", headers=h)
    assert r.status_code == 200
    tiles = r.json()["tiles"]
    assert "在浇注" in tiles
    assert "固化中" in tiles


def test_pour_requires_claim(client: TestClient):
    h = _login(client)
    draft = client.post(
        "/api/jobs/draft",
        headers=h,
        json={
            "job_code": "RC-TEST-NO-CLAIM",
            "mold_id": 1,
            "recipe_id": 1,
            "pail_id": 1,
            "is_trial": True,
        },
    )
    assert draft.status_code == 200
    job_id = draft.json()["job"]["id"]
    r = client.post(
        "/api/actions/pour",
        headers=h,
        json={"job_id": job_id, "vacuum_kpa": 92, "clamp_ok": True},
    )
    assert r.status_code == 400
    assert "占模具" in r.json()["error"]


def test_claim_and_pour_flow(client: TestClient):
    h = _login(client)
    r0 = client.post(
        "/api/actions/claim-mold",
        headers=h,
        json={"mold_id": 1, "job_id": 1, "lane": "A"},
    )
    assert r0.status_code == 200, r0.text
    r1 = client.post(
        "/api/actions/pour",
        headers=h,
        json={"job_id": 1, "vacuum_kpa": 92, "clamp_ok": True},
    )
    assert r1.status_code == 200, r1.text
    assert r1.json()["job"]["status"] == "在浇注"


def test_release_blocked_pending_sample(client: TestClient):
    h = _login(client)
    r = client.post("/api/qa/release/2", headers=h)
    assert r.status_code == 400
    assert "硬度" in r.json()["error"]


def test_open_cuts_registry(client: TestClient):
    h = _login(client)
    r = client.get("/api/open-cuts", headers=h)
    assert r.status_code == 200
    assert len(r.json()["cuts"]) == 15