"""SQLite  schema、迁移与种子导入。"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.config import FIXTURES, db_path

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY,
  username TEXT NOT NULL UNIQUE,
  password TEXT NOT NULL,
  display_name TEXT NOT NULL,
  role TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS resin_recipes (
  id INTEGER PRIMARY KEY,
  recipe_code TEXT NOT NULL UNIQUE,
  resin_type TEXT NOT NULL,
  hardener_pct REAL NOT NULL,
  filler_pct REAL NOT NULL,
  mix_minutes INTEGER NOT NULL,
  note TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS resin_pails (
  id INTEGER PRIMARY KEY,
  pail_code TEXT NOT NULL UNIQUE,
  recipe_id INTEGER NOT NULL REFERENCES resin_recipes(id),
  batch_lot TEXT NOT NULL,
  gross_kg REAL NOT NULL,
  remain_kg REAL NOT NULL,
  opened_at TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT '在库',
  location TEXT DEFAULT 'A区'
);

CREATE TABLE IF NOT EXISTS molds (
  id INTEGER PRIMARY KEY,
  mold_code TEXT NOT NULL UNIQUE,
  cavity_name TEXT NOT NULL,
  clamp_sensor_ok INTEGER NOT NULL DEFAULT 1,
  vacuum_line_ok INTEGER NOT NULL DEFAULT 1,
  status TEXT NOT NULL DEFAULT '空闲',
  last_job_id INTEGER DEFAULT NULL
);

CREATE TABLE IF NOT EXISTS mold_claims (
  id INTEGER PRIMARY KEY,
  mold_id INTEGER NOT NULL REFERENCES molds(id),
  job_id INTEGER NOT NULL,
  lane TEXT NOT NULL,
  claimed_by TEXT NOT NULL,
  claimed_at TEXT NOT NULL,
  released_at TEXT DEFAULT '',
  active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS cure_bays (
  id INTEGER PRIMARY KEY,
  bay_code TEXT NOT NULL UNIQUE,
  zone TEXT NOT NULL,
  probe_ok INTEGER NOT NULL DEFAULT 1,
  target_c REAL NOT NULL,
  status TEXT NOT NULL DEFAULT '空闲',
  current_job_id INTEGER DEFAULT NULL
);

CREATE TABLE IF NOT EXISTS casting_jobs (
  id INTEGER PRIMARY KEY,
  job_code TEXT NOT NULL UNIQUE,
  mold_id INTEGER NOT NULL REFERENCES molds(id),
  recipe_id INTEGER NOT NULL REFERENCES resin_recipes(id),
  pail_id INTEGER REFERENCES resin_pails(id),
  status TEXT NOT NULL,
  is_trial INTEGER NOT NULL DEFAULT 0,
  pour_weight_g REAL DEFAULT 0,
  return_weight_g REAL DEFAULT 0,
  vacuum_kpa REAL DEFAULT 0,
  clamp_ok INTEGER NOT NULL DEFAULT 0,
  archived INTEGER NOT NULL DEFAULT 0,
  hardness_prefilled INTEGER NOT NULL DEFAULT 0,
  demold_checked INTEGER NOT NULL DEFAULT 0,
  bay_id INTEGER REFERENCES cure_bays(id),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  operator TEXT DEFAULT '',
  note TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS pour_events (
  id INTEGER PRIMARY KEY,
  job_id INTEGER NOT NULL REFERENCES casting_jobs(id),
  event_type TEXT NOT NULL,
  detail TEXT DEFAULT '',
  recorded_at TEXT NOT NULL,
  operator TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS hardness_samples (
  id INTEGER PRIMARY KEY,
  sample_code TEXT NOT NULL UNIQUE,
  job_id INTEGER NOT NULL REFERENCES casting_jobs(id),
  shored_hb REAL DEFAULT NULL,
  result TEXT NOT NULL DEFAULT '待检',
  taken_at TEXT NOT NULL,
  resulted_at TEXT DEFAULT '',
  operator TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS release_stamps (
  id INTEGER PRIMARY KEY,
  job_id INTEGER NOT NULL REFERENCES casting_jobs(id),
  vacuum_stamp INTEGER NOT NULL DEFAULT 0,
  hardness_stamp INTEGER NOT NULL DEFAULT 0,
  stamped_at TEXT DEFAULT '',
  operator TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS job_timeline (
  id INTEGER PRIMARY KEY,
  job_id INTEGER NOT NULL REFERENCES casting_jobs(id),
  phase TEXT NOT NULL,
  message TEXT NOT NULL,
  at TEXT NOT NULL
);

-- resincast-14：同笔对齐台账。一笔 = 一张工单的一次刮净回称称重，
-- 同时承载浇出克数与余料回称克数；只有 aligned 笔是正式账。
CREATE TABLE IF NOT EXISTS weigh_pens (
  id INTEGER PRIMARY KEY,
  pen_code TEXT NOT NULL UNIQUE,
  job_id INTEGER NOT NULL REFERENCES casting_jobs(id),
  pail_id INTEGER REFERENCES resin_pails(id),
  mode TEXT NOT NULL DEFAULT 'jia',
  status TEXT NOT NULL DEFAULT 'aligned',
  pour_weight_g REAL NOT NULL,
  return_weight_g REAL NOT NULL,
  basin_scraped INTEGER NOT NULL DEFAULT 1,
  diff_g REAL NOT NULL DEFAULT 0,
  lane_note_ids TEXT NOT NULL DEFAULT '[]',
  operator TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  aligned_at TEXT NOT NULL DEFAULT ''
);

-- resincast-14：浇出 / 回称两路分笔流水（争用各写各的，本身不算对齐）。
CREATE TABLE IF NOT EXISTS weigh_lane_notes (
  id INTEGER PRIMARY KEY,
  note_code TEXT NOT NULL UNIQUE,
  job_id INTEGER NOT NULL REFERENCES casting_jobs(id),
  lane TEXT NOT NULL,
  weight_g REAL NOT NULL,
  basin_scraped INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'separate',
  pen_id INTEGER,
  operator TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  paired_at TEXT NOT NULL DEFAULT ''
);

-- resincast-14 乙写法：未咬合差额只进影子差重条，升正前不动正式两栏。
CREATE TABLE IF NOT EXISTS shadow_diff_weights (
  id INTEGER PRIMARY KEY,
  job_id INTEGER NOT NULL UNIQUE REFERENCES casting_jobs(id),
  pour_weight_g REAL NOT NULL DEFAULT 0,
  return_weight_g REAL NOT NULL DEFAULT 0,
  diff_g REAL NOT NULL DEFAULT 0,
  state TEXT NOT NULL DEFAULT 'await_pair',
  reason TEXT NOT NULL DEFAULT '',
  lane_pour_note_id INTEGER,
  lane_return_note_id INTEGER,
  pen_id INTEGER,
  operator TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_jobs_status ON casting_jobs(status);
CREATE INDEX IF NOT EXISTS idx_claims_active ON mold_claims(mold_id, active);
CREATE INDEX IF NOT EXISTS idx_bays_status ON cure_bays(status);
CREATE INDEX IF NOT EXISTS idx_weigh_pens_job ON weigh_pens(job_id);
CREATE INDEX IF NOT EXISTS idx_lane_notes_job ON weigh_lane_notes(job_id);
CREATE INDEX IF NOT EXISTS idx_shadow_state ON shadow_diff_weights(state);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def connect(path: Path | None = None) -> sqlite3.Connection:
    p = path or db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    # 双路并发写口时让 SQLite 写锁等待而不是立刻 database is locked
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def _insert_user(conn: sqlite3.Connection, row: dict[str, Any]) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO users (id, username, password, display_name, role) VALUES (?,?,?,?,?)",
        (row["id"], row["username"], row["password"], row["display_name"], row["role"]),
    )


def _insert_recipe(conn: sqlite3.Connection, row: dict[str, Any]) -> None:
    conn.execute(
        """INSERT OR IGNORE INTO resin_recipes
        (id, recipe_code, resin_type, hardener_pct, filler_pct, mix_minutes, note)
        VALUES (?,?,?,?,?,?,?)""",
        (
            row["id"],
            row["recipe_code"],
            row["resin_type"],
            row["hardener_pct"],
            row["filler_pct"],
            row["mix_minutes"],
            row.get("note", ""),
        ),
    )


def _insert_pail(conn: sqlite3.Connection, row: dict[str, Any]) -> None:
    conn.execute(
        """INSERT OR IGNORE INTO resin_pails
        (id, pail_code, recipe_id, batch_lot, gross_kg, remain_kg, opened_at, status, location)
        VALUES (?,?,?,?,?,?,?,?,?)""",
        (
            row["id"],
            row["pail_code"],
            row["recipe_id"],
            row["batch_lot"],
            row["gross_kg"],
            row["remain_kg"],
            row["opened_at"],
            row.get("status", "在库"),
            row.get("location", "A区"),
        ),
    )


def _insert_mold(conn: sqlite3.Connection, row: dict[str, Any]) -> None:
    conn.execute(
        """INSERT OR IGNORE INTO molds
        (id, mold_code, cavity_name, clamp_sensor_ok, vacuum_line_ok, status, last_job_id)
        VALUES (?,?,?,?,?,?,?)""",
        (
            row["id"],
            row["mold_code"],
            row["cavity_name"],
            row.get("clamp_sensor_ok", 1),
            row.get("vacuum_line_ok", 1),
            row.get("status", "空闲"),
            row.get("last_job_id"),
        ),
    )


def _insert_bay(conn: sqlite3.Connection, row: dict[str, Any]) -> None:
    conn.execute(
        """INSERT OR IGNORE INTO cure_bays
        (id, bay_code, zone, probe_ok, target_c, status, current_job_id)
        VALUES (?,?,?,?,?,?,?)""",
        (
            row["id"],
            row["bay_code"],
            row["zone"],
            row.get("probe_ok", 1),
            row["target_c"],
            row.get("status", "空闲"),
            row.get("current_job_id"),
        ),
    )


def _insert_job(conn: sqlite3.Connection, row: dict[str, Any]) -> None:
    conn.execute(
        """INSERT OR IGNORE INTO casting_jobs
        (id, job_code, mold_id, recipe_id, pail_id, status, is_trial, pour_weight_g,
         return_weight_g, vacuum_kpa, clamp_ok, archived, hardness_prefilled,
         demold_checked, bay_id, created_at, updated_at, operator, note)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            row["id"],
            row["job_code"],
            row["mold_id"],
            row["recipe_id"],
            row.get("pail_id"),
            row["status"],
            row.get("is_trial", 0),
            row.get("pour_weight_g", 0),
            row.get("return_weight_g", 0),
            row.get("vacuum_kpa", 0),
            row.get("clamp_ok", 0),
            row.get("archived", 0),
            row.get("hardness_prefilled", 0),
            row.get("demold_checked", 0),
            row.get("bay_id"),
            row["created_at"],
            row["updated_at"],
            row.get("operator", ""),
            row.get("note", ""),
        ),
    )


def _insert_sample(conn: sqlite3.Connection, row: dict[str, Any]) -> None:
    conn.execute(
        """INSERT OR IGNORE INTO hardness_samples
        (id, sample_code, job_id, shored_hb, result, taken_at, resulted_at, operator)
        VALUES (?,?,?,?,?,?,?,?)""",
        (
            row["id"],
            row["sample_code"],
            row["job_id"],
            row.get("shored_hb"),
            row.get("result", "待检"),
            row["taken_at"],
            row.get("resulted_at", ""),
            row.get("operator", ""),
        ),
    )


def _insert_weigh_pen(conn: sqlite3.Connection, row: dict[str, Any]) -> None:
    conn.execute(
        """INSERT OR IGNORE INTO weigh_pens
        (id, pen_code, job_id, pail_id, mode, status, pour_weight_g, return_weight_g,
         basin_scraped, diff_g, lane_note_ids, operator, created_at, aligned_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            row["id"],
            row["pen_code"],
            row["job_id"],
            row.get("pail_id"),
            row.get("mode", "jia"),
            row.get("status", "aligned"),
            row["pour_weight_g"],
            row["return_weight_g"],
            row.get("basin_scraped", 1),
            row.get("diff_g", 0),
            row.get("lane_note_ids", "[]"),
            row.get("operator", ""),
            row["created_at"],
            row.get("aligned_at", row["created_at"]),
        ),
    )


def _insert_lane_note(conn: sqlite3.Connection, row: dict[str, Any]) -> None:
    conn.execute(
        """INSERT OR IGNORE INTO weigh_lane_notes
        (id, note_code, job_id, lane, weight_g, basin_scraped, status, pen_id,
         operator, created_at, paired_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (
            row["id"],
            row["note_code"],
            row["job_id"],
            row["lane"],
            row["weight_g"],
            row.get("basin_scraped", 0),
            row.get("status", "separate"),
            row.get("pen_id"),
            row.get("operator", ""),
            row["created_at"],
            row.get("paired_at", ""),
        ),
    )


def _insert_shadow(conn: sqlite3.Connection, row: dict[str, Any]) -> None:
    conn.execute(
        """INSERT OR IGNORE INTO shadow_diff_weights
        (id, job_id, pour_weight_g, return_weight_g, diff_g, state, reason,
         lane_pour_note_id, lane_return_note_id, pen_id, operator, created_at, updated_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            row["id"],
            row["job_id"],
            row.get("pour_weight_g", 0),
            row.get("return_weight_g", 0),
            row.get("diff_g", 0),
            row.get("state", "await_pair"),
            row.get("reason", ""),
            row.get("lane_pour_note_id"),
            row.get("lane_return_note_id"),
            row.get("pen_id"),
            row.get("operator", ""),
            row["created_at"],
            row.get("updated_at", row["created_at"]),
        ),
    )


def load_seed(conn: sqlite3.Connection, fixture_path: Path | None = None) -> None:
    path = fixture_path or FIXTURES
    if not path.exists():
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    for u in data.get("users", []):
        _insert_user(conn, u)
    for r in data.get("resin_recipes", []):
        _insert_recipe(conn, r)
    for p in data.get("resin_pails", []):
        _insert_pail(conn, p)
    for m in data.get("molds", []):
        _insert_mold(conn, m)
    for b in data.get("cure_bays", []):
        _insert_bay(conn, b)
    for j in data.get("casting_jobs", []):
        _insert_job(conn, j)
    for p in data.get("weigh_pens", []):
        _insert_weigh_pen(conn, p)
    for n in data.get("weigh_lane_notes", []):
        _insert_lane_note(conn, n)
    for s in data.get("shadow_diff_weights", []):
        _insert_shadow(conn, s)
    for s in data.get("hardness_samples", []):
        _insert_sample(conn, s)
    conn.commit()


def bootstrap(path: Path | None = None) -> sqlite3.Connection:
    conn = connect(path)
    init_schema(conn)
    n = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if n == 0:
        load_seed(conn)
    return conn


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {k: row[k] for k in row.keys()}