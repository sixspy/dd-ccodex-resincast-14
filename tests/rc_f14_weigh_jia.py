"""resincast-14 · 甲写法（weigh_jia）。

主链路口径：「浇注重量与余料回称须同笔对齐」。
甲写法要求浇出克数与刮净余料回称折入同一数据库事务：
  * 1850g 浇出 与 120g 刮净回称 必须出现在同一笔记账里；
  * 两数对不齐（缺一边 / 未刮净 / 质量平衡不咬合）则整包打回，
    浇注正式重量行与回称正式栏零改，料桶库存零动；
  * 分笔写入（same_pen=False 或两路各记各的）不算对齐。

本文件盯的是「动作写口服务」（backend.actions_svc）的同笔写口，
重点防守题面事故形态：失败时只改余料正式行、浇出正式行仍是旧数。
"""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import actions_svc, reports_svc, weighing
from backend.casting import jobs as job_svc
from backend.db import bootstrap
from backend.inventory import pails as pail_svc
from backend.main import app
from backend.rules import RuleError

ROOT = Path(__file__).resolve().parents[1]

ANCHOR_POUR_G = 1850.0
ANCHOR_RETURN_G = 120.0


# ---------------------------------------------------------------------------
# 夹具：每个测试一个全新临时库（含 fixtures/seed.json，RC-251201-02 在册）
# ---------------------------------------------------------------------------


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "rc_f14_weigh_jia.db"


@pytest.fixture()
def conn(db_path: Path):
    c = bootstrap(db_path)
    yield c
    c.close()


@pytest.fixture()
def client(db_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("RESINCAST_DB", str(db_path))
    import backend.main as main_mod

    main_mod._conn = None
    c = bootstrap(db_path)
    main_mod._conn = c
    with TestClient(app) as tc:
        yield tc
    main_mod._conn = None
    c.close()


def login(client: TestClient) -> dict[str, str]:
    r = client.post("/api/login", json={"username": "cast01", "password": "cast01"})
    assert r.status_code == 200, r.text
    return {"X-Token": r.json()["token"]}


def prepare_pouring(
    conn,
    *,
    code: str,
    mold_id: int = 1,
    recipe_id: int = 1,
    pail_id: int | None = 1,
    operator: str = "cast01",
) -> int:
    """建档 → 占模 → 开浇注，返回处于「在浇注」的工单 id。"""
    job = job_svc.create_draft_job(
        conn,
        job_code=code,
        mold_id=mold_id,
        recipe_id=recipe_id,
        pail_id=pail_id,
        is_trial=False,
        operator=operator,
    )
    jid = int(job["id"])
    actions_svc.claim_mold(
        conn, mold_id=mold_id, job_id=jid, lane="A", operator=operator
    )
    actions_svc.start_pour(
        conn, job_id=jid, vacuum_kpa=92, clamp_ok=True, operator=operator
    )
    # 开浇注的占模前置已校验；释放活动占用，便于同一库内构造多张对照工单
    actions_svc.release_mold_claim(conn, jid, operator)
    return jid


def prepare_pouring_via_api(client: TestClient, headers: dict, code: str) -> int:
    r = client.post(
        "/api/jobs/draft",
        headers=headers,
        json={
            "job_code": code,
            "mold_id": 1,
            "recipe_id": 1,
            "pail_id": 1,
            "is_trial": False,
        },
    )
    assert r.status_code == 200, r.text
    jid = r.json()["job"]["id"]
    r = client.post(
        "/api/actions/claim-mold",
        headers=headers,
        json={"mold_id": 1, "job_id": jid, "lane": "A"},
    )
    assert r.status_code == 200, r.text
    r = client.post(
        "/api/actions/pour",
        headers=headers,
        json={"job_id": jid, "vacuum_kpa": 92, "clamp_ok": True},
    )
    assert r.status_code == 200, r.text
    return jid


# ---------------------------------------------------------------------------
# 甲写法： canonical 1850 / 120 必须落在同一笔
# ---------------------------------------------------------------------------


def test_jia_anchor_1850_120_in_one_pen_one_transaction(conn):
    jid = prepare_pouring(conn, code="RC-251201-02-JIA")
    pail_before = float(
        conn.execute("SELECT remain_kg FROM resin_pails WHERE id = 1").fetchone()[0]
    )

    out = actions_svc.record_same_pen_weigh(
        conn,
        job_id=jid,
        pour_weight_g=ANCHOR_POUR_G,
        return_weight_g=ANCHOR_RETURN_G,
        basin_scraped=True,
        operator="cast01",
    )

    pen = out["pen"]
    assert pen["status"] == "aligned"
    assert pen["mode"] == "jia"
    assert float(pen["pour_weight_g"]) == ANCHOR_POUR_G
    assert float(pen["return_weight_g"]) == ANCHOR_RETURN_G
    assert float(pen["diff_g"]) == pytest.approx(1730.0, abs=1e-6)
    assert int(pen["basin_scraped"]) == 1
    assert pen["pen_code"]

    # 同一工单只有这一笔正式台账（不是两笔）
    pen_count = conn.execute(
        "SELECT COUNT(*) FROM weigh_pens WHERE job_id = ?", (jid,)
    ).fetchone()[0]
    assert pen_count == 1

    # 浇注工单服务的两栏由同一事务一起写入
    job = job_svc.get_job(conn, jid)
    assert float(job["pour_weight_g"]) == ANCHOR_POUR_G
    assert float(job["return_weight_g"]) == ANCHOR_RETURN_G

    # 料桶库存：浇出 1850g 离桶、刮净回称 120g 回桶，净减 1730g
    pail_after = float(
        conn.execute("SELECT remain_kg FROM resin_pails WHERE id = 1").fetchone()[0]
    )
    assert pail_before - pail_after == pytest.approx(1.730, abs=0.001)

    events = conn.execute(
        "SELECT event_type, detail FROM pour_events WHERE job_id = ? ORDER BY id",
        (jid,),
    ).fetchall()
    types = [r["event_type"] for r in events]
    assert "浇出扣桶" in types
    assert "余料回桶" in types
    assert any("120" in r["detail"] and "回桶" in r["detail"] for r in events)

    # 时间线同一笔记账锚点
    timeline = job_svc.timeline(conn, jid)
    assert any(
        "同笔" in t["phase"] and "1850" in t["message"] and "120" in t["message"]
        for t in timeline
    )

    align = weighing.job_alignment(conn, jid)
    assert align["aligned"] is True
    assert align["state"] == "aligned"
    assert align["pen_code"] == pen["pen_code"]


# ---------------------------------------------------------------------------
# 失败测甲：对不齐整包打回，正式两栏零改（严防只改余料行、浇出仍旧数）
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "patch, expected_msg",
    [
        ({"return_weight_g": None}, "同笔"),  # 少回称一边
        ({"return_weight_g": 0.0}, "正"),  # 回称为空读
        ({"pour_weight_g": 1850.0, "return_weight_g": 2000.0}, "对不齐"),  # 平衡不咬合
        ({"basin_scraped": False}, "刮净"),  # 盆未刮净
    ],
)
def test_jia_misaligned_package_rejected_with_zero_formal_change(
    conn, db_path: Path, patch: dict, expected_msg: str
):
    jid = prepare_pouring(conn, code=f"RC-F14-JIA-BAD-{abs(hash(str(patch)))}")

    before = conn.execute(
        "SELECT pour_weight_g, return_weight_g FROM casting_jobs WHERE id = ?",
        (jid,),
    ).fetchone()
    before_pour, before_return = float(before["pour_weight_g"]), float(
        before["return_weight_g"]
    )
    pail_before = float(
        conn.execute("SELECT remain_kg FROM resin_pails WHERE id = 1").fetchone()[0]
    )
    pens_before = conn.execute("SELECT COUNT(*) FROM weigh_pens").fetchone()[0]

    kwargs = dict(
        job_id=jid,
        pour_weight_g=ANCHOR_POUR_G,
        return_weight_g=ANCHOR_RETURN_G,
        basin_scraped=True,
        operator="cast01",
    )
    kwargs.update(patch)

    with pytest.raises(RuleError) as exc:
        actions_svc.record_same_pen_weigh(conn, **kwargs)
    assert expected_msg in str(exc.value)

    # 用全新连接核对：打回结果已落为「什么都没发生」
    fresh = bootstrap(db_path)  # bootstrap 只建表/补种，不影响数据
    try:
        after = fresh.execute(
            "SELECT pour_weight_g, return_weight_g FROM casting_jobs WHERE id = ?",
            (jid,),
        ).fetchone()
        assert float(after["pour_weight_g"]) == before_pour
        assert float(after["return_weight_g"]) == before_return
        pail_after = float(
            fresh.execute(
                "SELECT remain_kg FROM resin_pails WHERE id = 1"
            ).fetchone()[0]
        )
        assert pail_after == pail_before
        pens_after = fresh.execute("SELECT COUNT(*) FROM weigh_pens").fetchone()[0]
        assert pens_after == pens_before
    finally:
        fresh.close()


def test_jia_failure_keeps_old_pour_number_not_just_return_row(conn, db_path: Path):
    """题面事故复现口径：浇出栏是旧数 1600，失败包不得只把余料栏改掉。"""
    jid = prepare_pouring(conn, code="RC-F14-JIA-OLD-NUM")
    # 模拟此前浇出栏已有的旧数（分笔事故里浇出一路未更新正式行）
    conn.execute(
        "UPDATE casting_jobs SET pour_weight_g = 1600, return_weight_g = 0 WHERE id = ?",
        (jid,),
    )
    conn.commit()

    with pytest.raises(RuleError):
        actions_svc.record_same_pen_weigh(
            conn,
            job_id=jid,
            pour_weight_g=ANCHOR_POUR_G,
            return_weight_g=None,  # 回称一边缺失 → 整包打回
            basin_scraped=True,
            operator="cast01",
        )

    fresh = bootstrap(db_path)
    try:
        row = fresh.execute(
            "SELECT pour_weight_g, return_weight_g FROM casting_jobs WHERE id = ?",
            (jid,),
        ).fetchone()
        assert float(row["pour_weight_g"]) == 1600.0  # 旧浇出数原样不动
        assert float(row["return_weight_g"]) == 0.0  # 余料正式行也不得单边改
    finally:
        fresh.close()


def test_jia_mid_transaction_failure_rolls_back_job_and_pen(conn, monkeypatch):
    """同一事务内库存写口失败时，工单两栏与笔台账一并回滚。"""
    jid = prepare_pouring(conn, code="RC-F14-JIA-ROLLBACK")

    def _boom(*_args, **_kwargs):
        raise RuleError("模拟料桶库存写口失败")

    monkeypatch.setattr(pail_svc, "settle_weigh_pen", _boom)

    with pytest.raises(RuleError, match="库存写口失败"):
        actions_svc.record_same_pen_weigh(
            conn,
            job_id=jid,
            pour_weight_g=ANCHOR_POUR_G,
            return_weight_g=ANCHOR_RETURN_G,
            basin_scraped=True,
            operator="cast01",
        )

    row = conn.execute(
        "SELECT pour_weight_g, return_weight_g FROM casting_jobs WHERE id = ?",
        (jid,),
    ).fetchone()
    assert float(row["pour_weight_g"]) == 0.0
    assert float(row["return_weight_g"]) == 0.0
    assert (
        conn.execute("SELECT COUNT(*) FROM weigh_pens WHERE job_id = ?", (jid,)).fetchone()[0]
        == 0
    )


def test_jia_split_flag_is_refused_by_action_write_port(conn):
    """旧的分笔开关 same_pen=False 仍然拒绝，且不留任何正式改动。"""
    jid = prepare_pouring(conn, code="RC-F14-JIA-SPLIT-FLAG")
    with pytest.raises(RuleError, match="同笔"):
        actions_svc.record_pour_weight(
            conn,
            job_id=jid,
            pour_weight_g=ANCHOR_POUR_G,
            return_weight_g=ANCHOR_RETURN_G,
            operator="cast01",
            same_pen=False,
        )
    row = conn.execute(
        "SELECT pour_weight_g, return_weight_g FROM casting_jobs WHERE id = ?",
        (jid,),
    ).fetchone()
    assert float(row["pour_weight_g"]) == 0.0
    assert float(row["return_weight_g"]) == 0.0


# ---------------------------------------------------------------------------
# HTTP 写口与工单页读模型
# ---------------------------------------------------------------------------


def test_jia_http_weigh_pen_endpoint_and_jobs_page_alignment(client: TestClient):
    h = login(client)
    jid = prepare_pouring_via_api(client, h, "RC-F14-JIA-HTTP-01")

    r = client.post(
        "/api/actions/weigh-pen",
        headers=h,
        json={
            "job_id": jid,
            "pour_weight_g": ANCHOR_POUR_G,
            "return_weight_g": ANCHOR_RETURN_G,
            "basin_scraped": True,
        },
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True
    assert body["pen"]["status"] == "aligned"
    assert body["pen"]["mode"] == "jia"

    detail = client.get(f"/api/jobs/{jid}", headers=h).json()
    assert detail["job"]["pour_weight_g"] == ANCHOR_POUR_G
    assert detail["job"]["return_weight_g"] == ANCHOR_RETURN_G
    assert detail["job"]["weigh"]["aligned"] is True

    items = client.get("/api/jobs", headers=h).json()["items"]
    item = next(j for j in items if j["id"] == jid)
    assert item["weigh"]["aligned"] is True
    assert item["weigh"]["pen_code"] == body["pen"]["pen_code"]


def test_jia_http_mismatch_returns_400_and_keeps_columns(client: TestClient):
    h = login(client)
    jid = prepare_pouring_via_api(client, h, "RC-F14-JIA-HTTP-BAD")
    r = client.post(
        "/api/actions/weigh-pen",
        headers=h,
        json={
            "job_id": jid,
            "pour_weight_g": ANCHOR_POUR_G,
            "return_weight_g": 5000.0,  # 回称远超浇出，对不齐
            "basin_scraped": True,
        },
    )
    assert r.status_code == 400
    assert "对不齐" in r.json()["error"]

    detail = client.get(f"/api/jobs/{jid}", headers=h).json()
    assert detail["job"]["pour_weight_g"] == 0
    assert detail["job"]["return_weight_g"] == 0
    assert detail["job"]["weigh"]["aligned"] is False


def test_legacy_pour_weight_endpoint_keeps_same_pen_contract(client: TestClient):
    h = login(client)
    jid_ok = prepare_pouring_via_api(client, h, "RC-F14-JIA-LEGACY-OK")
    r = client.post(
        "/api/actions/pour-weight",
        headers=h,
        json={
            "job_id": jid_ok,
            "pour_weight_g": ANCHOR_POUR_G,
            "return_weight_g": ANCHOR_RETURN_G,
            "same_pen": True,
            "basin_scraped": True,
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["job"]["pour_weight_g"] == ANCHOR_POUR_G

    # 分笔开关在写口最前面拒绝，无需再构造工单，也不得有任何落账
    r = client.post(
        "/api/actions/pour-weight",
        headers=h,
        json={
            "job_id": jid_ok,
            "pour_weight_g": ANCHOR_POUR_G,
            "return_weight_g": ANCHOR_RETURN_G,
            "same_pen": False,
        },
    )
    assert r.status_code == 400
    assert "同笔" in r.json()["error"]

    # 同一已对齐工单上再发缺回称的包：校验失败整包打回，旧正式笔不受影响
    r = client.post(
        "/api/actions/pour-weight",
        headers=h,
        json={"job_id": jid_ok, "pour_weight_g": ANCHOR_POUR_G},
    )
    assert r.status_code == 400
    assert "同笔" in r.json()["error"] or "一边" in r.json()["error"]
    detail = client.get(f"/api/jobs/{jid_ok}", headers=h).json()
    assert detail["job"]["return_weight_g"] == ANCHOR_RETURN_G
    assert detail["job"]["weigh"]["aligned"] is True


# ---------------------------------------------------------------------------
# 报表 / 指标台：未对齐的模不得算进「已浇完」
# ---------------------------------------------------------------------------


def test_report_poured_complete_counts_only_aligned_pens(conn):
    base = reports_svc.daily_summary(conn)["poured_complete"]

    j_split = prepare_pouring(conn, code="RC-F14-JIA-REPORT-SPLIT")
    actions_svc.record_weigh_lane(
        conn, job_id=j_split, lane="pour", weight_g=ANCHOR_POUR_G, operator="cast01"
    )
    actions_svc.record_weigh_lane(
        conn,
        job_id=j_split,
        lane="return",
        weight_g=ANCHOR_RETURN_G,
        basin_scraped=True,
        operator="cast01",
    )
    after_split = reports_svc.daily_summary(conn)
    assert after_split["poured_complete"] == base  # 分笔两路人账不算已浇完

    j_aligned = prepare_pouring(conn, code="RC-F14-JIA-REPORT-ALIGNED")
    actions_svc.record_same_pen_weigh(
        conn,
        job_id=j_aligned,
        pour_weight_g=ANCHOR_POUR_G,
        return_weight_g=ANCHOR_RETURN_G,
        basin_scraped=True,
        operator="cast01",
    )
    after_align = reports_svc.daily_summary(conn)
    assert after_align["poured_complete"] == base + 1
    assert after_align["weigh_unaligned"] >= 1


def test_metrics_summary_exposes_poured_complete(client: TestClient):
    h = login(client)
    r = client.get("/api/metrics/summary", headers=h)
    assert r.status_code == 200, r.text
    data = r.json()
    assert "poured_complete" in data
    assert isinstance(data["poured_complete"], int)
    # 指标台页面必须有「已浇完（同笔对齐）」口径，而不是只数状态桶
    dash = (ROOT / "frontend" / "js" / "views" / "metric_dashboard.js").read_text(
        encoding="utf-8"
    )
    assert "已浇完" in dash
    assert "pouredComplete" in dash
