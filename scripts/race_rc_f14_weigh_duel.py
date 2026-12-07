#!/usr/bin/env python3
"""resincast-14 · race_rc_f14_weigh_duel.py

浇出 / 回称两路并发双请求「对打」记分脚本。

流程：
  1. 登录 cast01，新建一张对打工单并走完 建档→占模→开浇注；
  2. 用线程池同时发出两路分笔请求：
       浇出一路 POST /api/actions/weigh-lane  lane=pour    1850g
       回称一路 POST /api/actions/weigh-lane  lane=return  120g（盆已刮净）
     —— 争用口径：两路无业务锁、各写各的，必须双双 200；
  3. 对打分笔记账审计：分笔落账不得被记成同笔对齐，正式两栏不得单边改，
     指标台/报表的「已浇完」不得因这两笔分笔增加；料桶页对账影子条
     不得被标成「已回称入账」；
  4. 第二回合调用乙路原子升正 POST /api/actions/weigh-pair，
     断言 1850/120 出现在同一笔、正式两栏齐、料桶净减 1730g、
     对账笔标记已回桶入账、已浇完 +1。

退出码：全部记分项 PASS → 0；任一 FAIL → 1。
用法：
  python scripts/race_rc_f14_weigh_duel.py [--base-url http://127.0.0.1:13711]
环境变量 RC_RACE_BASE 可指定默认地址。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

POUR_G = 1850.0
RETURN_G = 120.0
NET_G = POUR_G - RETURN_G  # 1730g 净耗


class Scorecard:
    def __init__(self) -> None:
        self.items: list[tuple[bool, str, str]] = []

    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        self.items.append((bool(ok), name, detail))
        tag = "[PASS]" if ok else "[FAIL]"
        line = f"{tag} {name}"
        if detail:
            line += f" — {detail}"
        print(line, flush=True)
        return ok

    @property
    def passed(self) -> int:
        return sum(1 for ok, _, _ in self.items if ok)

    @property
    def failed(self) -> int:
        return sum(1 for ok, _, _ in self.items if not ok)

    def summary(self) -> int:
        print(
            f"\n对打记分：PASS {self.passed} / FAIL {self.failed} "
            f"（共 {len(self.items)} 项）",
            flush=True,
        )
        if self.failed == 0:
            print("结论：浇出 1850g 与刮净回称 120g 同笔对齐口径成立，"
                  "分笔未冒充已齐。", flush=True)
            return 0
        print("结论：存在分笔冒充对齐或争用失败，禁止交付。", flush=True)
        return 1


def http_json(
    base: str,
    method: str,
    path: str,
    token: str | None = None,
    body: dict | None = None,
    timeout: float = 30.0,
) -> tuple[int, dict]:
    url = base.rstrip("/") + path
    data = None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-Token"] = token
    if body is not None:
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw or "{}")
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw or "{}")
        except json.JSONDecodeError:
            return e.code, {"error": raw[:500]}
    except Exception as exc:  # noqa: BLE001 - 脚本需把网络错误记成分项失败
        return 0, {"error": f"{type(exc).__name__}: {exc}"}


def now_code() -> str:
    return "RC-RACE-F14-" + datetime.now(timezone.utc).strftime("%m%d%H%M%S") + f"-{os.getpid()%1000:03d}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="resincast-14 浇出/回称双路对打记分")
    parser.add_argument(
        "--base-url",
        default=os.environ.get("RC_RACE_BASE", "http://127.0.0.1:13711"),
        help="服务地址，默认 http://127.0.0.1:13711 或 $RC_RACE_BASE",
    )
    parser.add_argument("--user", default="cast01")
    parser.add_argument("--password", default="cast01")
    args = parser.parse_args(argv)

    base = args.base_url.rstrip("/")
    sc = Scorecard()
    print(f"=== resincast-14 对打记分脚本  target={base} ===", flush=True)

    # 0. 健康检查 / 登录
    status, health = http_json(base, "GET", "/api/health")
    if not sc.check("服务健康 /api/health", status == 200, f"http={status} body={health}"):
        return sc.summary()

    status, login = http_json(
        base, "POST", "/api/login",
        body={"username": args.user, "password": args.password},
    )
    token = login.get("token")
    if not sc.check("登录获取令牌", status == 200 and bool(token), f"http={status}"):
        return sc.summary()

    # 1. 建对打工单并推进到浇注中
    code = now_code()
    status, draft = http_json(
        base, "POST", "/api/jobs/draft", token,
        {"job_code": code, "mold_id": 1, "recipe_id": 1, "pail_id": 1, "is_trial": False},
    )
    if not sc.check("新建对打工单", status == 200 and draft.get("ok"), f"{code} http={status} {draft.get('error','')}"):
        return sc.summary()
    job_id = int(draft["job"]["id"])

    status, claim = http_json(
        base, "POST", "/api/actions/claim-mold", token,
        {"mold_id": 1, "job_id": job_id, "lane": "A"},
    )
    sc.check("占模（车道 A）", status == 200 and claim.get("ok"), f"http={status} {claim.get('error','')}")

    status, pour = http_json(
        base, "POST", "/api/actions/pour", token,
        {"job_id": job_id, "vacuum_kpa": 92, "clamp_ok": True},
    )
    if not sc.check("开浇注进入在浇注", status == 200 and pour.get("ok"), f"http={status} {pour.get('error','')}"):
        return sc.summary()

    def pail_remain() -> float | None:
        st, data = http_json(base, "GET", "/api/inventory/pails", token)
        if st != 200:
            return None
        for p in data.get("items", []):
            if int(p["id"]) == 1:
                return float(p["remain_kg"])
        return None

    remain_before = pail_remain()
    st, metrics0 = http_json(base, "GET", "/api/metrics/summary", token)
    poured_before = int(metrics0.get("poured_complete", -1)) if st == 200 else -1

    # 2. 两路并发对打：同一屏障后同时发出
    barrier = threading_barrier(2)

    def duel_lane(lane: str, weight: float, scraped: bool):
        barrier.wait(timeout=15)
        t0 = time.time()
        st, body = http_json(
            base, "POST", "/api/actions/weigh-lane", token,
            {
                "job_id": job_id,
                "lane": lane,
                "weight_g": weight,
                "basin_scraped": scraped,
            },
            timeout=60,
        )
        return lane, st, body, round((time.time() - t0) * 1000)

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_pour = pool.submit(duel_lane, "pour", POUR_G, False)
        f_return = pool.submit(duel_lane, "return", RETURN_G, True)
        res_pour = f_pour.result(timeout=90)
        res_return = f_return.result(timeout=90)

    pour_lane, st_p, body_p, ms_p = res_pour
    ret_lane, st_r, body_r, ms_r = res_return
    sc.check(
        "争用①浇出一路无锁写口成功",
        st_p == 200 and body_p.get("ok") is True,
        f"http={st_p} {ms_p}ms note={body_p.get('note', {}).get('note_code')} err={body_p.get('error','')}",
    )
    sc.check(
        "争用②回称一路无锁写口成功",
        st_r == 200 and body_r.get("ok") is True,
        f"http={st_r} {ms_r}ms note={body_r.get('note', {}).get('note_code')} err={body_r.get('error','')}",
    )
    both_codes = {
        body_p.get("note", {}).get("note_code"),
        body_r.get("note", {}).get("note_code"),
    }
    sc.check("两路各写各的（两笔不同流水号）", len({c for c in both_codes if c}) == 2,
             f"codes={both_codes}")

    # 3. 分笔记账审计：不得算齐
    st, detail = http_json(base, "GET", f"/api/jobs/{job_id}", token)
    job = detail.get("job", {})
    weigh = job.get("weigh", {})
    sc.check(
        "分笔后工单两栏未被单边改写（仍为 0）",
        float(job.get("pour_weight_g", -1)) == 0.0
        and float(job.get("return_weight_g", -1)) == 0.0,
        f"pour={job.get('pour_weight_g')} return={job.get('return_weight_g')}",
    )
    sc.check(
        "分笔状态不被判定为同笔对齐",
        weigh.get("aligned") is False,
        f"state={weigh.get('state')} reason={weigh.get('reason')}",
    )

    st, recon = http_json(base, "GET", "/api/weigh/reconciliation", token)
    rec = recon.get("reconciliation", {}) if st == 200 else {}
    shadow_rows = [s for s in rec.get("shadows", []) if int(s.get("job_id", -1)) == job_id]
    pen_rows = [p for p in rec.get("pens", []) if int(p.get("job_id", -1)) == job_id]
    sc.check(
        "影子差重条独立挂账（差额=1730g）",
        len(shadow_rows) == 1 and abs(float(shadow_rows[0].get("diff_g", 0)) - NET_G) < 0.01,
        json.dumps(shadow_rows, ensure_ascii=False)[:300],
    )
    sc.check(
        "料桶页对账未把影子差重误标成已回称入账",
        all(s.get("return_posted") is False and "已回称入账" not in str(s.get("label", ""))
            for s in shadow_rows) and len(pen_rows) == 0,
        f"shadow_labels={[s.get('label') for s in shadow_rows]}",
    )

    st, metrics1 = http_json(base, "GET", "/api/metrics/summary", token)
    poured_after_split = int(metrics1.get("poured_complete", -1)) if st == 200 else -1
    sc.check(
        "分笔后指标台「已浇完」不增加",
        poured_after_split == poured_before,
        f"before={poured_before} after_split={poured_after_split}",
    )
    st, report = http_json(base, "GET", "/api/reports/shift", token)
    rep_poured = report.get("report", {}).get("summary", {}).get("poured_complete")
    sc.check(
        "报表服务未把未对齐模算进已浇完",
        st == 200 and rep_poured == poured_after_split,
        f"report.poured_complete={rep_poured}",
    )

    # 4. 第二回合：乙路原子升正
    st, pair = http_json(base, "POST", "/api/actions/weigh-pair", token, {"job_id": job_id})
    sc.check(
        "两数咬合后原子升正成功",
        st == 200 and pair.get("ok") is True and pair.get("pen", {}).get("status") == "aligned",
        f"http={st} {pair.get('error','')}",
    )
    pen = pair.get("pen", {})
    sc.check(
        "同一笔记账同时包含 1850g 浇出与 120g 回称",
        float(pen.get("pour_weight_g", 0)) == POUR_G
        and float(pen.get("return_weight_g", 0)) == RETURN_G
        and abs(float(pen.get("diff_g", 0)) - NET_G) < 1e-6
        and pen.get("mode") == "yi",
        f"pen={json.dumps(pen, ensure_ascii=False)[:300]}",
    )

    st, detail2 = http_json(base, "GET", f"/api/jobs/{job_id}", token)
    job2 = detail2.get("job", {})
    sc.check(
        "升正后工单正式两栏齐（1850 / 120）且对齐标志为真",
        float(job2.get("pour_weight_g", 0)) == POUR_G
        and float(job2.get("return_weight_g", 0)) == RETURN_G
        and job2.get("weigh", {}).get("aligned") is True,
        f"pour={job2.get('pour_weight_g')} return={job2.get('return_weight_g')} aligned={job2.get('weigh',{}).get('aligned')}",
    )

    remain_after = pail_remain()
    if remain_before is not None and remain_after is not None:
        delta_kg = round(remain_before - remain_after, 3)
        sc.check(
            "料桶库存净减 1.730kg（浇出扣桶 1.850 + 刮净回桶 +0.120）",
            abs(delta_kg - 1.730) < 0.005,
            f"before={remain_before}kg after={remain_after}kg delta={delta_kg}kg",
        )
    else:
        sc.check("料桶库存核对", False, f"before={remain_before} after={remain_after}")

    st, recon2 = http_json(base, "GET", "/api/weigh/reconciliation", token)
    rec2 = recon2.get("reconciliation", {}) if st == 200 else {}
    pen2 = [p for p in rec2.get("pens", []) if int(p.get("job_id", -1)) == job_id]
    shadow2 = [s for s in rec2.get("shadows", []) if int(s.get("job_id", -1)) == job_id]
    sc.check(
        "料桶页对账：升正笔标记已回称入账，影子条移除",
        len(pen2) == 1 and pen2[0].get("return_posted") is True
        and "已回称入账" in str(pen2[0].get("label", "")) and len(shadow2) == 0,
        f"pens={len(pen2)} shadows={len(shadow2)}",
    )

    st, metrics2 = http_json(base, "GET", "/api/metrics/summary", token)
    poured_after_pair = int(metrics2.get("poured_complete", -1)) if st == 200 else -1
    sc.check(
        "升正后指标台「已浇完」+1",
        poured_after_pair == poured_before + 1,
        f"before={poured_before} after_pair={poured_after_pair}",
    )

    return sc.summary()


def threading_barrier(parties: int):
    import threading

    return threading.Barrier(parties)


if __name__ == "__main__":
    sys.exit(main())
