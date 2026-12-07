"""班组报表 API。"""
from __future__ import annotations

from fastapi.testclient import TestClient

from tests.test_smoke import _login, client  # noqa: F401


def test_shift_report(client: TestClient):
    h = _login(client)
    r = client.get("/api/reports/shift", headers=h)
    assert r.status_code == 200
    rep = r.json()["report"]
    assert "summary" in rep
    assert "molds" in rep
    assert len(rep["bays"]) >= 1


def test_mold_catalog_import():
    from backend.mold_catalog import list_by_series, lookup

    assert lookup("MOLD-A-01") is not None
    assert len(list_by_series("RC-A")) >= 10