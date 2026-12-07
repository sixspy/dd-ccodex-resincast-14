"""门户登录与会话令牌。"""
from __future__ import annotations

import secrets
import sqlite3
from typing import Any

from backend.config import LOGIN_DEMO_PASS, LOGIN_DEMO_USER
from backend.db import row_to_dict

_SESSIONS: dict[str, dict[str, Any]] = {}


def ensure_demo_user(conn: sqlite3.Connection) -> None:
    row = conn.execute(
        "SELECT id FROM users WHERE username = ?", (LOGIN_DEMO_USER,)
    ).fetchone()
    if row:
        return
    conn.execute(
        "INSERT INTO users (username, password, display_name, role) VALUES (?,?,?,?)",
        (LOGIN_DEMO_USER, LOGIN_DEMO_PASS, "冷铸甲班", "operator"),
    )
    conn.commit()


def login(conn: sqlite3.Connection, username: str, password: str) -> dict[str, Any]:
    ensure_demo_user(conn)
    row = conn.execute(
        "SELECT * FROM users WHERE username = ? AND password = ?",
        (username.strip(), password),
    ).fetchone()
    if not row:
        raise PermissionError("用户名或口令错误")
    user = row_to_dict(row)
    token = secrets.token_urlsafe(24)
    _SESSIONS[token] = {
        "id": user["id"],
        "username": user["username"],
        "display_name": user["display_name"],
        "role": user["role"],
    }
    return {"token": token, "user": _SESSIONS[token]}


def logout(token: str | None) -> None:
    if token and token in _SESSIONS:
        del _SESSIONS[token]


def current(token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    return _SESSIONS.get(token)


def require(token: str | None, write: bool = False) -> dict[str, Any]:
    user = current(token)
    if not user:
        raise PermissionError("未登录")
    if write and user.get("role") == "viewer":
        raise PermissionError("只读账号禁止写入")
    return user