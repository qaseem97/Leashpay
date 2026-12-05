"""Local user accounts for the LeashPay UI: sign up and log in.

Passwords are never stored: only a salted scrypt hash. Accounts live in a small
SQLite file next to the audit log (config.USERS_DB, ignored by git).
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import sqlite3
import time

import config

USERNAME_RE = re.compile(r"^[a-z0-9_.-]{3,20}$")
MIN_PASSWORD = 8
_SCRYPT = dict(n=2 ** 14, r=8, p=1, dklen=32)


def _conn(db: str | None = None) -> sqlite3.Connection:
    c = sqlite3.connect(db or config.USERS_DB)
    c.row_factory = sqlite3.Row
    c.execute(
        """CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, display_name TEXT NOT NULL,
            salt BLOB NOT NULL, pw_hash BLOB NOT NULL, created_at REAL NOT NULL)"""
    )
    return c


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)


def _public(row: sqlite3.Row) -> dict:
    return {"user_id": row["user_id"], "username": row["username"], "display_name": row["display_name"]}


def signup(username: str, password: str, display_name: str = "", db: str | None = None) -> dict:
    """Create an account. Raises ValueError with a message for the user."""
    username = (username or "").strip().lower()
    if not USERNAME_RE.match(username):
        raise ValueError("Username: 3-20 characters, letters, digits, dot, dash or underscore.")
    if len(password or "") < MIN_PASSWORD:
        raise ValueError(f"Password must be at least {MIN_PASSWORD} characters.")
    salt = os.urandom(16)
    user = {"user_id": f"user-{username}", "username": username,
            "display_name": (display_name or "").strip()[:40] or username}
    try:
        with _conn(db) as c:
            c.execute("INSERT INTO users VALUES (?, ?, ?, ?, ?, ?)",
                      (user["user_id"], username, user["display_name"], salt, _hash(password, salt), time.time()))
    except sqlite3.IntegrityError:
        raise ValueError("That username is taken.") from None
    return user


def login(username: str, password: str, db: str | None = None) -> dict | None:
    """Returns the user on a correct password, otherwise None (same answer for unknown users)."""
    row = _conn(db).execute("SELECT * FROM users WHERE username=?",
                            ((username or "").strip().lower(),)).fetchone()
    if row is None:
        _hash(password or "", b"\0" * 16)  # same work either way, so timing does not reveal usernames
        return None
    return _public(row) if hmac.compare_digest(_hash(password or "", row["salt"]), row["pw_hash"]) else None
