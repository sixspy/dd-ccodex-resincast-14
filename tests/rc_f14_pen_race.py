"""resincast-14 · 笔争用（pen_race）。

争用失败测的断言口径：
  * 浇出一路与回称一路是两条独立写口，并发下「无业务锁、各写各的」，
    两路都必须成功（不得 database is locked / 丢笔 / 互相覆盖）；
  * 但两路分笔成功 ≠ 同笔对齐：分笔状态下正式两栏不动、
    报表「已浇完」不得加；
  * 随后乙路原子升正，1850/120 才进入同一笔并结算库存。

另有端到端测试直接拉起 uvicorn 并运行
scripts/race_rc_f14_weigh_duel.py 对打记分脚本。
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from backend import actions_svc, reports_svc, weighing
from backend.casting import jobs as job_svc
from backend.db import bootstrap, connect

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "race_rc_f14_weigh_duel.py"

ANCHOR_POUR_G = 1850.0
ANCHOR_RETURN_G = 120.0


def _prepare(conn, code: str) -> int:
    job = job_svc.create_draft_job(
        conn,
        job_code=code,
        mold_id=1,
        recipe_id=1,
        pail_id=1,
        is_trial=False,
        operator="race",
    )
    jid = int(job["id"])
    actions_svc.claim_mold(
        conn, mold_id=1, job_id=jid, lane="A", operator="race"
    )
    actions_svc.start_pour(
        conn, job_id=jid, vacuum_kpa=92, clamp_ok=True, operator="race"
    )
    return jid


def test_pen_race_two_lanes_concurrent_both_succeed_and_split_not_aligned(tmp_path: Path):
    db_path = tmp_path / "rc_f14_pen_race.db"
    setup = bootstrap(db_path)
    jid = _prepare(setup, "RC-F14-RACE-DUEL")
    setup.close()

    barrier = threading.Barrier(2)
    errors: list[BaseException] = []

    def write_lane(lane: str, weight: float, scraped: bool):
        # 每个并发路使用独立连接（等价于两个 HTTP 请求/两个工作线程）
        c = connect(db_path)
        c.execute("PRAGMA busy_timeout = 15000")
        try:
            barrier.wait(timeout=10)  # 尽量同时砸向写口
            result = actions_svc.record_weigh_lane(
                c,
                job_id=jid,
                lane=lane,
                weight_g=weight,
                basin_scraped=scraped,
                operator="race-duel",
            )
            return result
        except BaseException as exc:  # noqa: BLE001 - 收集后在主线程断言
            errors.append(exc)
            raise
        finally:
            c.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_pour = pool.submit(write_lane, "pour", ANCHOR_POUR_G, False)
        f_return = pool.submit(write_lane, "return", ANCHOR_RETURN_G, True)
        r_pour = f_pour.result(timeout=60)
        r_return = f_return.result(timeout=60)

    assert errors == [], errors
    assert r_pour["note"]["lane"] == "pour"
    assert float(r_pour["note"]["weight_g"]) == ANCHOR_POUR_G
    assert r_return["note"]["lane"] == "return"
    assert float(r_return["note"]["weight_g"]) == ANCHOR_RETURN_G
    assert r_pour["note"]["note_code"] != r_return["note"]["note_code"]

    # 独立连接核对落账结果：两笔分流水都在
    auditor = connect(db_path)
    try:
        notes = auditor.execute(
            "SELECT lane, status, weight_g FROM weigh_lane_notes WHERE job_id=? ORDER BY lane",
            (jid,),
        ).fetchall()
        assert [r["lane"] for r in notes] == ["pour", "return"]
        assert all(r["status"] == "separate" for r in notes)

        align = weighing.job_alignment(auditor, jid)
        assert align["aligned"] is False
        assert align["can_pair"] is True

        job = auditor.execute(
            "SELECT pour_weight_g, return_weight_g FROM casting_jobs WHERE id=?",
            (jid,),
        ).fetchone()
        assert float(job["pour_weight_g"]) == 0.0
        assert float(job["return_weight_g"]) == 0.0

        summary = reports_svc.daily_summary(auditor)
        # 本工单此前没有任何正式笔 → 不贡献已浇完
        assert summary["poured_complete"] >= 1  # 种子里 RC-251125-07 的笔
        aligned_jobs = {
            r[0]
            for r in auditor.execute(
                "SELECT DISTINCT job_id FROM weigh_pens WHERE status='aligned'"
            ).fetchall()
        }
        assert jid not in aligned_jobs
    finally:
        auditor.close()

    # 两路咬合后原子升正 → 同一笔、两栏齐、库存结算
    settle = bootstrap(db_path)
    try:
        promoted = actions_svc.promote_yi_pen(settle, job_id=jid, operator="race-duel")
        assert promoted["promoted"] is True
        pen = promoted["pen"]
        assert float(pen["pour_weight_g"]) == 1850.0
        assert float(pen["return_weight_g"]) == 120.0
        assert float(pen["diff_g"]) == pytest.approx(1730.0, abs=1e-6)

        summary = reports_svc.daily_summary(settle)
        assert summary["poured_complete"] >= 2  # 种子一笔 + 对打一笔
        align = weighing.job_alignment(settle, jid)
        assert align["aligned"] is True
    finally:
        settle.close()


def test_race_script_file_is_valid_and_present():
    assert SCRIPT.is_file()
    import py_compile

    py_compile.compile(str(SCRIPT), doraise=True)


def _wait_health(port: int, timeout: float = 40.0) -> None:
    deadline = time.time() + timeout
    last: Exception | None = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/api/health", timeout=2
            ) as resp:
                if resp.status == 200:
                    return
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(0.5)
    raise RuntimeError(f"uvicorn 未就绪: {last}")


def test_race_duel_script_end_to_end_against_uvicorn(tmp_path: Path):
    pytest.importorskip("uvicorn")
    # 找一个空闲端口
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()

    db_path = tmp_path / "race_server.db"
    env = os.environ.copy()
    env["RESINCAST_DB"] = str(db_path)
    env["PYTHONPATH"] = str(ROOT)
    env["RC_RACE_BASE"] = f"http://127.0.0.1:{port}"

    server = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "backend.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        _wait_health(port)
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--base-url", f"http://127.0.0.1:{port}"],
            capture_output=True,
            text=True,
            timeout=180,
            env=env,
            cwd=str(ROOT),
        )
        print("---- race script stdout ----")
        print(proc.stdout)
        if proc.stderr:
            print("---- race script stderr ----")
            print(proc.stderr)
        assert proc.returncode == 0, f"对打脚本记分失败:\n{proc.stdout}\n{proc.stderr}"
        assert "[FAIL]" not in proc.stdout
        assert "1850" in proc.stdout and "120" in proc.stdout
        assert "PASS" in proc.stdout
    finally:
        server.terminate()
        try:
            out, _ = server.communicate(timeout=15)
        except subprocess.TimeoutExpired:
            server.kill()
            out, _ = server.communicate()
        if out and "Traceback" in out:
            print("---- uvicorn output ----")
            print(out[-4000:])
