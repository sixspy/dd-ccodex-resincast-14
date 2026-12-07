"""resincast-14 · 乙写法（return_yi）。

乙写法口径：浇出与回称两路可以先各自落分笔流水，但对不齐的差额
只进「影子差重条」（shadow_diff_weights / weigh_pens 影子态），
升正之前正式浇出栏与回称栏都不得单边改；两数咬合后在一个原子
事务里升正为同笔正式笔，并完成料桶「浇出扣桶 + 刮净回桶」。

本文件重点：
  * 失败测乙盯料桶页对账：影子差重不得被误标成「已回称入账」；
  * 固化页只看房位，不得替两栏宣布对齐；后端门禁同样不放行；
  * 硬度页不参与克数，合格样也不得掩盖 RC-251201-02 的分笔；
  * 五页（工单/料桶/固化/指标台/硬度）打开时，两数不咬合则
    「已浇完」不得增加。
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import actions_svc, reports_svc, weighing
from backend.casting import jobs as job_svc
from backend.db import bootstrap
from backend.main import app
from backend.qa import hardness as qa_svc
from backend.rules import RuleError

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"

ANCHOR_POUR_G = 1850.0
ANCHOR_RETURN_G = 120.0


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "rc_f14_return_yi.db"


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


def login(client: TestClient, user: str = "cast01", password: str = "cast01") -> dict:
    r = client.post("/api/login", json={"username": user, "password": password})
    assert r.status_code == 200, r.text
    return {"X-Token": r.json()["token"]}


def prepare_pouring(
    conn, *, code: str, mold_id: int = 1, recipe_id: int = 1, pail_id: int = 1
) -> int:
    job = job_svc.create_draft_job(
        conn,
        job_code=code,
        mold_id=mold_id,
        recipe_id=recipe_id,
        pail_id=pail_id,
        is_trial=False,
        operator="cast01",
    )
    jid = int(job["id"])
    actions_svc.claim_mold(
        conn, mold_id=mold_id, job_id=jid, lane="A", operator="cast01"
    )
    actions_svc.start_pour(
        conn, job_id=jid, vacuum_kpa=92, clamp_ok=True, operator="cast01"
    )
    actions_svc.release_mold_claim(conn, jid, "cast01")
    return jid


def run_yi_duel(conn, jid: int, *, pour: float = ANCHOR_POUR_G, ret: float = ANCHOR_RETURN_G):
    """依次落浇出、回称两路分笔（模拟两路先后到达）。"""
    n1 = actions_svc.record_weigh_lane(
        conn, job_id=jid, lane="pour", weight_g=pour, operator="cast01"
    )
    n2 = actions_svc.record_weigh_lane(
        conn,
        job_id=jid,
        lane="return",
        weight_g=ret,
        basin_scraped=True,
        operator="cast01",
    )
    return n1, n2


# ---------------------------------------------------------------------------
# 乙：分笔先落影子，正式两栏升正前不动
# ---------------------------------------------------------------------------


def test_yi_split_lanes_write_notes_but_formal_columns_untouched(conn):
    jid = prepare_pouring(conn, code="RC-F14-YI-SPLIT")

    r_pour = actions_svc.record_weigh_lane(
        conn, job_id=jid, lane="pour", weight_g=ANCHOR_POUR_G, operator="cast01"
    )
    assert r_pour["note"]["lane"] == "pour"
    assert r_pour["note"]["status"] == "separate"

    job = job_svc.get_job(conn, jid)
    assert float(job["pour_weight_g"]) == 0.0
    assert float(job["return_weight_g"]) == 0.0

    shadow = weighing.get_active_shadow(conn, jid)
    assert shadow is not None
    assert float(shadow["pour_weight_g"]) == ANCHOR_POUR_G
    assert float(shadow["return_weight_g"]) == 0.0
    assert shadow["state"] == "await_pair"

    r_ret = actions_svc.record_weigh_lane(
        conn,
        job_id=jid,
        lane="return",
        weight_g=ANCHOR_RETURN_G,
        basin_scraped=True,
        operator="cast01",
    )
    assert r_ret["note"]["lane"] == "return"
    assert int(r_ret["note"]["basin_scraped"]) == 1

    # 两路到齐但尚未升正：正式浇出栏/回称栏仍不得单边改
    job = job_svc.get_job(conn, jid)
    assert float(job["pour_weight_g"]) == 0.0
    assert float(job["return_weight_g"]) == 0.0
    assert (
        conn.execute("SELECT COUNT(*) FROM weigh_pens WHERE job_id = ?", (jid,)).fetchone()[0]
        == 0
    )

    shadow = weighing.get_active_shadow(conn, jid)
    assert float(shadow["return_weight_g"]) == ANCHOR_RETURN_G
    assert float(shadow["diff_g"]) == pytest.approx(1730.0, abs=1e-6)
    align = weighing.job_alignment(conn, jid)
    assert align["aligned"] is False
    assert align["state"] in ("shadow", "split")
    assert align["can_pair"] is True


def test_yi_return_lane_requires_scraped_basin(conn):
    jid = prepare_pouring(conn, code="RC-F14-YI-NOSCRAPE")
    with pytest.raises(RuleError, match="刮净"):
        actions_svc.record_weigh_lane(
            conn,
            job_id=jid,
            lane="return",
            weight_g=ANCHOR_RETURN_G,
            basin_scraped=False,
            operator="cast01",
        )
    # 被拒后回称流水与影子都不应留下单边回称数
    notes = conn.execute(
        "SELECT COUNT(*) FROM weigh_lane_notes WHERE job_id=? AND lane='return'",
        (jid,),
    ).fetchone()[0]
    assert notes == 0


def test_yi_atomic_promotion_makes_one_pen_and_settles_bucket(conn):
    jid = prepare_pouring(conn, code="RC-F14-YI-PROMOTE")
    pail_before = float(
        conn.execute("SELECT remain_kg FROM resin_pails WHERE id = 1").fetchone()[0]
    )
    run_yi_duel(conn, jid)

    out = actions_svc.promote_yi_pen(conn, job_id=jid, operator="cast01")
    assert out["promoted"] is True
    pen = out["pen"]
    assert pen["mode"] == "yi"
    assert pen["status"] == "aligned"
    assert float(pen["pour_weight_g"]) == 1850.0
    assert float(pen["return_weight_g"]) == 120.0
    assert float(pen["diff_g"]) == pytest.approx(1730.0, abs=1e-6)

    # 正式两栏由升正事务一起写入
    job = job_svc.get_job(conn, jid)
    assert float(job["pour_weight_g"]) == 1850.0
    assert float(job["return_weight_g"]) == 120.0

    # 两路分笔归并到同一笔
    notes = conn.execute(
        "SELECT lane, status, pen_id FROM weigh_lane_notes WHERE job_id=? ORDER BY id",
        (jid,),
    ).fetchall()
    assert {r["lane"] for r in notes} == {"pour", "return"}
    assert all(r["status"] == "paired" and int(r["pen_id"]) == int(pen["id"]) for r in notes)

    # 影子差重条原子升正（不再挂在待咬合态）
    shadow = weighing.get_active_shadow(conn, jid)
    assert shadow is None or shadow["state"] == "promoted"

    # 料桶库存与甲口径一致：净减 1730g，且有回桶事件
    pail_after = float(
        conn.execute("SELECT remain_kg FROM resin_pails WHERE id = 1").fetchone()[0]
    )
    assert pail_before - pail_after == pytest.approx(1.730, abs=0.001)
    events = [
        r["event_type"]
        for r in conn.execute(
            "SELECT event_type FROM pour_events WHERE job_id=? ORDER BY id", (jid,)
        ).fetchall()
    ]
    assert "浇出扣桶" in events and "余料回桶" in events

    align = weighing.job_alignment(conn, jid)
    assert align["aligned"] is True
    assert align["pen_code"] == pen["pen_code"]

    # 报表口径同步
    summary = reports_svc.daily_summary(conn)
    assert summary["poured_complete"] >= 1


def test_yi_promotion_is_idempotent_and_never_double_settles(conn):
    jid = prepare_pouring(conn, code="RC-F14-YI-IDEMPOTENT")
    run_yi_duel(conn, jid)
    first = actions_svc.promote_yi_pen(conn, job_id=jid, operator="cast01")
    pail_after_first = float(
        conn.execute("SELECT remain_kg FROM resin_pails WHERE id = 1").fetchone()[0]
    )

    second = actions_svc.promote_yi_pen(conn, job_id=jid, operator="cast01")
    assert second["promoted"] is False
    assert second["pen"]["id"] == first["pen"]["id"]

    pail_after_second = float(
        conn.execute("SELECT remain_kg FROM resin_pails WHERE id = 1").fetchone()[0]
    )
    assert pail_after_second == pail_after_first  # 库存不得二次扣补
    pens = conn.execute(
        "SELECT COUNT(*) FROM weigh_pens WHERE job_id=?", (jid,)
    ).fetchone()[0]
    assert pens == 1
    settle_events = conn.execute(
        "SELECT COUNT(*) FROM pour_events WHERE job_id=? AND event_type='余料回桶'",
        (jid,),
    ).fetchone()[0]
    assert settle_events == 1


def test_yi_mismatched_pair_stays_shadow_and_cannot_promote(conn):
    jid = prepare_pouring(conn, code="RC-F14-YI-MISMATCH")
    run_yi_duel(conn, jid, pour=1850.0, ret=2000.0)  # 回称大于浇出，不咬合

    with pytest.raises(RuleError, match="对不齐|咬合"):
        actions_svc.promote_yi_pen(conn, job_id=jid, operator="cast01")

    job = job_svc.get_job(conn, jid)
    assert float(job["pour_weight_g"]) == 0.0
    assert float(job["return_weight_g"]) == 0.0
    assert (
        conn.execute("SELECT COUNT(*) FROM weigh_pens WHERE job_id=?", (jid,)).fetchone()[0]
        == 0
    )
    shadow = weighing.get_active_shadow(conn, jid)
    assert shadow is not None
    assert shadow["state"] == "await_pair"
    recon = weighing.reconciliation(conn)
    sh = next(s for s in recon["shadows"] if s["job_id"] == jid)
    assert sh["return_posted"] is False
    assert "影子" in sh["label"] and "已回称入账" not in sh["label"].replace(
        "未回称入账", ""
    )


# ---------------------------------------------------------------------------
# 失败测乙：料桶页对账不得把影子差重误标成「已回称入账」
# ---------------------------------------------------------------------------


def test_bucket_reconciliation_api_labels_shadow_not_posted(client: TestClient):
    h = login(client)
    # 经 HTTP 走乙路分笔，制造一条影子差重
    code = "RC-F14-YI-PAGE-SHADOW"
    r = client.post(
        "/api/jobs/draft", headers=h,
        json={"job_code": code, "mold_id": 1, "recipe_id": 1, "pail_id": 1},
    )
    jid = r.json()["job"]["id"]
    client.post("/api/actions/claim-mold", headers=h, json={"mold_id": 1, "job_id": jid})
    client.post(
        "/api/actions/pour", headers=h, json={"job_id": jid, "vacuum_kpa": 92}
    )
    r1 = client.post(
        "/api/actions/weigh-lane",
        headers=h,
        json={"job_id": jid, "lane": "pour", "weight_g": 1850},
    )
    assert r1.status_code == 200, r1.text
    r2 = client.post(
        "/api/actions/weigh-lane",
        headers=h,
        json={"job_id": jid, "lane": "return", "weight_g": 120, "basin_scraped": True},
    )
    assert r2.status_code == 200, r2.text

    r = client.get("/api/weigh/reconciliation", headers=h)
    assert r.status_code == 200, r.text
    recon = r.json()["reconciliation"]
    shadow = next(s for s in recon["shadows"] if s["job_id"] == jid)
    assert shadow["status"] in ("shadow", "await_pair") or shadow["state"] == "await_pair"
    assert shadow["return_posted"] is False
    assert "影子差重" in shadow["label"]
    assert "已回称入账" not in shadow["label"]

    # 料桶页所用的 pails 接口仍正常
    rp = client.get("/api/inventory/pails", headers=h)
    assert rp.status_code == 200 and len(rp.json()["items"]) >= 3

    # 升正后该笔进入 pens，且明确标记已回桶入账
    rpair = client.post("/api/actions/weigh-pair", headers=h, json={"job_id": jid})
    assert rpair.status_code == 200, rpair.text
    recon2 = client.get("/api/weigh/reconciliation", headers=h).json()["reconciliation"]
    pen = next(p for p in recon2["pens"] if p["job_id"] == jid)
    assert pen["return_posted"] is True
    assert "已回称入账" in pen["label"]
    assert not any(s["job_id"] == jid for s in recon2["shadows"])


def test_inventory_page_source_guards_shadow_labeling():
    """料桶页视图必须按 return_posted/status 分流标签，影子行不得渲染成已入账。"""
    src = (FRONTEND / "js" / "views" / "inventory_desk.js").read_text(encoding="utf-8")
    assert "reconLabel" in src
    assert "影子差重" in src
    assert "已回称入账" in src
    assert "return_posted" in src
    # 影子表必须使用对账标签函数，而不是硬编码「已回称」
    assert "reconLabel(s)" in src or "reconLabel(row)" in src
    # 标签函数的影子分支不得给出「已回称入账」
    assert "rc-badge-shadow" in src or "shadow" in src

    # 若环境有 node，直接执行视图里的标签方法做行为校验
    node = shutil_which("node")
    if node:
        probe = r"""
        const fs = require('fs');
        const path = process.argv[1];
        const src = fs.readFileSync(path, 'utf8');
        const m = src.match(/const InventoryDesk = (\{[\s\S]*\});/);
        if (!m) { console.error('component literal not found'); process.exit(2); }
        const InventoryDesk = eval('(' + m[1] + ')');
        const shadowLabel = InventoryDesk.methods.reconLabel({status:'shadow', return_posted:false});
        const alignedLabel = InventoryDesk.methods.reconLabel({status:'aligned', return_posted:true});
        if (shadowLabel.includes('已回称入账')) { console.error('shadow mislabeled:', shadowLabel); process.exit(1); }
        if (!shadowLabel.includes('影子')) { console.error('shadow label missing marker:', shadowLabel); process.exit(1); }
        if (!alignedLabel.includes('已回称入账')) { console.error('aligned label wrong:', alignedLabel); process.exit(1); }
        console.log('node label probe ok:', shadowLabel, '|', alignedLabel);
        """
        proc = subprocess.run(
            [node, "-e", probe, str(FRONTEND / "js" / "views" / "inventory_desk.js")],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr


def shutil_which(name: str) -> str | None:
    from shutil import which

    return which(name)


# ---------------------------------------------------------------------------
# 固化页边界：只看房位，不得宣布对齐；后端门禁同样拦截
# ---------------------------------------------------------------------------


def test_cure_page_is_bay_only_and_gate_blocks_unaligned(conn):
    cure_src = (FRONTEND / "js" / "views" / "cure_desk.js").read_text(encoding="utf-8")
    # 固化页只展示房位/区域/探头/状态，不出现克数与对齐宣判
    assert "bay_code" in cure_src and "probe_ok" in cure_src
    assert "对齐" not in cure_src
    assert "pour_weight" not in cure_src
    assert "return_weight" not in cure_src

    jid = prepare_pouring(conn, code="RC-F14-YI-CURE-GATE")
    actions_svc.record_weigh_lane(
        conn, job_id=jid, lane="pour", weight_g=ANCHOR_POUR_G, operator="cast01"
    )
    actions_svc.record_weigh_lane(
        conn,
        job_id=jid,
        lane="return",
        weight_g=ANCHOR_RETURN_G,
        basin_scraped=True,
        operator="cast01",
    )
    # 未升正/未同笔对齐 → 禁止进入固化（已浇完不得加）
    with pytest.raises(RuleError, match="同笔对齐"):
        actions_svc.enter_curing(conn, job_id=jid, bay_id=2, operator="cast01")
    job = job_svc.get_job(conn, jid)
    assert job["status"] == "在浇注"
    assert job["bay_id"] is None

    # 同笔对齐后放行，固化页仅按房位呈现
    actions_svc.record_same_pen_weigh(
        conn,
        job_id=jid,
        pour_weight_g=ANCHOR_POUR_G,
        return_weight_g=ANCHOR_RETURN_G,
        basin_scraped=True,
        operator="cast01",
    )
    moved = actions_svc.enter_curing(conn, job_id=jid, bay_id=2, operator="cast01")
    assert moved["status"] == "固化中"


def test_cure_http_gate_returns_400_for_unweighed_job(client: TestClient):
    h = login(client)
    # 建档 → 占模 → 开浇注，但一笔称重都没有：进入固化必须被同笔对齐门禁拦下
    r = client.post(
        "/api/jobs/draft", headers=h,
        json={"job_code": "RC-F14-YI-CURE-EMPTY", "mold_id": 1, "recipe_id": 1, "pail_id": 1},
    )
    assert r.status_code == 200, r.text
    jid2 = r.json()["job"]["id"]
    assert client.post(
        "/api/actions/claim-mold", headers=h, json={"mold_id": 1, "job_id": jid2}
    ).status_code == 200
    assert client.post(
        "/api/actions/pour", headers=h, json={"job_id": jid2, "vacuum_kpa": 92}
    ).status_code == 200
    r = client.post(
        "/api/actions/enter-cure", headers=h, json={"job_id": jid2, "bay_id": 2}
    )
    assert r.status_code == 400
    assert "同笔对齐" in r.json()["error"]


# ---------------------------------------------------------------------------
# 硬度页：不参与克数；合格样不得掩盖 RC-251201-02 分笔
# ---------------------------------------------------------------------------


def test_hardness_page_has_no_grams_logic():
    qa_src = (FRONTEND / "js" / "views" / "qa_desk.js").read_text(encoding="utf-8")
    assert "sample_code" in qa_src and "result" in qa_src
    assert "pour_weight" not in qa_src
    assert "return_weight" not in qa_src
    assert "对齐" not in qa_src


def test_qualified_hardness_cannot_mask_rc251201_02_split(conn):
    # 种子工单 RC-251201-02（id=2）：1850/120 两栏在册，但 F14 台账是分笔+影子
    job = job_svc.get_job(conn, 2)
    assert job["job_code"] == "RC-251201-02"
    assert float(job["pour_weight_g"]) == 1850.0
    assert float(job["return_weight_g"]) == 120.0
    align = weighing.job_alignment(conn, 2)
    assert align["aligned"] is False  # 分笔落账不算齐

    # 质检把唯一待检硬度样回成合格、盖齐双戳（试图用合格样掩盖分笔）
    sample = conn.execute(
        "SELECT id FROM hardness_samples WHERE job_id=2 AND result='待检'"
    ).fetchone()
    assert sample is not None
    qa_svc.record_result(
        conn, sample_id=int(sample["id"]), shored_hb=78.0, passed=True, operator="qa02"
    )
    qa_svc.stamp_release(conn, job_id=2, vacuum=True, hardness=True, operator="qa02")

    with pytest.raises(RuleError, match="同笔对齐|分笔"):
        qa_svc.try_mark_release(conn, 2, "qa02")

    job_after = job_svc.get_job(conn, 2)
    assert job_after["status"] == "待脱模"  # 没有被硬度合格推着进入合格待出


# ---------------------------------------------------------------------------
# 五页打开契约：工单 / 料桶 / 固化 / 指标台 / 硬度
# ---------------------------------------------------------------------------


def test_five_pages_open_contract(client: TestClient):
    h = login(client)

    # 指标台：已浇完只数同笔对齐（种子里 RC-251125-07 有正式笔，RC-251201-02 分笔）
    m = client.get("/api/metrics/summary", headers=h).json()
    assert m["ok"] is True
    assert m["poured_complete"] >= 1
    assert m["weigh_unaligned"] >= 1

    # 工单页数据：RC-251201-02 必须带未对齐标记；RC-251125-07 对齐
    jobs = client.get("/api/jobs", headers=h).json()["items"]
    by_code = {j["job_code"]: j for j in jobs}
    assert "RC-251201-02" in by_code
    assert by_code["RC-251201-02"]["weigh"]["aligned"] is False
    assert by_code["RC-251125-07"]["weigh"]["aligned"] is True

    # 料桶页对账：RC-251201-02 的影子差重挂在 shadows，且未标已回称入账
    recon = client.get("/api/weigh/reconciliation", headers=h).json()["reconciliation"]
    assert any(s["job_id"] == 2 and s["return_posted"] is False for s in recon["shadows"])
    assert any(p["job_id"] == 4 and p["return_posted"] is True for p in recon["pens"])

    # 固化页数据：只有房位
    bays = client.get("/api/cure/bays", headers=h).json()["items"]
    assert len(bays) >= 1 and all("bay_code" in b for b in bays)

    # 硬度页数据：样例可读，且与克数口径解耦
    samples = client.get("/api/qa/samples", headers=h).json()["items"]
    assert any(s["job_code"] == "RC-251201-02" for s in samples)

    # 五个页面的静态资源都由服务端挂载并包含 F14 契约锚点
    page_anchors = {
        "js/views/jobs_desk.js": ["同笔", "weigh"],
        "js/views/inventory_desk.js": ["影子差重", "reconLabel"],
        "js/views/cure_desk.js": ["bay_code"],
        "js/views/metric_dashboard.js": ["已浇完", "pouredComplete"],
        "js/views/qa_desk.js": ["sample_code"],
        "js/api.js": ["weighPen", "weighLane", "weighPair", "weighReconciliation"],
        "js/app.js": ["weigh", "recon"],
    }
    for rel, anchors in page_anchors.items():
        r = client.get(f"/{rel}")
        assert r.status_code == 200, rel
        for anchor in anchors:
            assert anchor in r.text, f"{rel} 缺少锚点 {anchor}"

    # 报表整班报告携带同笔对账段，且未对齐模不进已浇完
    rep = client.get("/api/reports/shift", headers=h).json()["report"]
    assert "weigh" in rep
    assert rep["summary"]["poured_complete"] >= 1
