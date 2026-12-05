"""Local user accounts for the LeashPay UI: sign up and log in.

Passwords are never stored: only a salted PBKDF2-SHA256 hash. Accounts live in a
small SQLite file next to the audit log (config.USERS_DB, ignored by git).

PBKDF2 is used because every Python build has it; hashlib.scrypt is missing on
some (macOS system Python with LibreSSL). Accounts created earlier with scrypt
still log in wherever scrypt is available.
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
ALGO = "pbkdf2_sha256"
PBKDF2_ITERATIONS = 600_000
_SCRYPT = dict(n=2 ** 14, r=8, p=1, dklen=32)


def _conn(db: str | None = None) -> sqlite3.Connection:
    c = sqlite3.connect(db or config.USERS_DB)
    c.row_factory = sqlite3.Row
    c.execute(
        """CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, display_name TEXT NOT NULL,
            salt BLOB NOT NULL, pw_hash BLOB NOT NULL, created_at REAL NOT NULL,
            algo TEXT NOT NULL DEFAULT 'scrypt')"""
    )
    # Databases made before the algo column existed hold scrypt hashes.
    if "algo" not in [r[1] for r in c.execute("PRAGMA table_info(users)")]:
        c.execute("ALTER TABLE users ADD COLUMN algo TEXT NOT NULL DEFAULT 'scrypt'")
        c.commit()
    return c


def _hash(password: str, salt: bytes, algo: str = ALGO) -> bytes | None:
    """None when this Python cannot compute the given algorithm."""
    if algo == "scrypt":
        if not hasattr(hashlib, "scrypt"):
            return None
        return hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)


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
            c.execute("INSERT INTO users (user_id, username, display_name, salt, pw_hash, created_at, algo) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?)",
                      (user["user_id"], username, user["display_name"], salt, _hash(password, salt), time.time(),
                       ALGO))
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
    got = _hash(password or "", row["salt"], row["algo"])
    return _public(row) if got is not None and hmac.compare_digest(got, row["pw_hash"]) else None
