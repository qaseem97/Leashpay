"""Tamper-evident audit log (SQLite + SHA-256 hash chain) and dispute receipts."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time

import config

GENESIS = "0" * 64
FIELDS = ("ts", "event", "actor", "mandate_id", "mandate_hash", "request", "cart_json",
          "total_eur", "decision", "risk_score", "reasons_json", "payment_ref")


def _conn(db: str | None = None) -> sqlite3.Connection:
    c = sqlite3.connect(db or config.AUDIT_DB, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.execute(
        """CREATE TABLE IF NOT EXISTS entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL, event TEXT, actor TEXT, mandate_id TEXT, mandate_hash TEXT,
            request TEXT, cart_json TEXT, total_eur REAL, decision TEXT,
            risk_score INTEGER, reasons_json TEXT, payment_ref TEXT,
            prev_hash TEXT, hash TEXT)"""
    )
    return c


def _hash(record: dict, prev_hash: str) -> str:
    body = json.dumps({k: record[k] for k in FIELDS}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256((prev_hash + body).encode()).hexdigest()


def append(event: str, actor: str, mandate_id: str, mandate_hash: str, request: str, cart: list[dict],
           total_eur: float, decision: str, risk_score: int, reasons: list[str], payment_ref: str = "",
           db: str | None = None) -> dict:
    c = _conn(db)
    row = c.execute("SELECT hash FROM entries ORDER BY id DESC LIMIT 1").fetchone()
    prev = row["hash"] if row else GENESIS
    rec = {
        "ts": round(time.time(), 3), "event": event, "actor": actor, "mandate_id": mandate_id,
        "mandate_hash": mandate_hash, "request": request,
        "cart_json": json.dumps(cart, sort_keys=True), "total_eur": float(total_eur),
        "decision": decision, "risk_score": int(risk_score),
        "reasons_json": json.dumps(reasons), "payment_ref": payment_ref or "",
    }
    rec["prev_hash"], rec["hash"] = prev, _hash(rec, prev)
    cur = c.execute(
        f"INSERT INTO entries ({', '.join(FIELDS)}, prev_hash, hash) VALUES ({', '.join('?' * (len(FIELDS) + 2))})",
        [rec[k] for k in FIELDS] + [rec["prev_hash"], rec["hash"]],
    )
    c.commit()
    rec["id"] = cur.lastrowid
    return rec


def list_entries(db: str | None = None) -> list[dict]:
    return [dict(r) for r in _conn(db).execute("SELECT * FROM entries ORDER BY id DESC")]


def verify_chain(db: str | None = None) -> tuple[bool, int | None]:
    """Returns (ok, first_bad_id)."""
    prev = GENESIS
    for r in _conn(db).execute("SELECT * FROM entries ORDER BY id ASC"):
        r = dict(r)
        if r["prev_hash"] != prev or _hash(r, prev) != r["hash"]:
            return False, r["id"]
        prev = r["hash"]
    return True, None


def recent_payments(mandate_id: str, db: str | None = None) -> list[dict]:
    from policy import cart_signature

    rows = _conn(db).execute(
        "SELECT ts, cart_json FROM entries WHERE mandate_id=? AND event IN ('PAID') ORDER BY id DESC LIMIT 20",
        (mandate_id,),
    )
    return [{"ts": r["ts"], "cart_signature": cart_signature(json.loads(r["cart_json"]))} for r in rows]


def receipt(entry_id: int, db: str | None = None) -> dict | None:
    r = _conn(db).execute("SELECT * FROM entries WHERE id=?", (entry_id,)).fetchone()
    if not r:
        return None
    r = dict(r)
    body = {
        "receipt_type": "LeashPay dispute receipt",
        "entry_id": r["id"],
        "timestamp": r["ts"],
        "actor": r["actor"],
        "mandate_id": r["mandate_id"],
        "mandate_hash": r["mandate_hash"],
        "request": r["request"],
        "cart": json.loads(r["cart_json"]),
        "total_eur": r["total_eur"],
        "decision": r["decision"],
        "reasons": json.loads(r["reasons_json"]),
        "payment_ref": r["payment_ref"],
        "audit_entry_hash": r["hash"],
    }
    body["receipt_hash"] = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    return body


def tamper(entry_id: int, db: str | None = None) -> None:
    """DEMO ONLY: edit a stored row without fixing its hash, to show detection."""
    c = _conn(db)
    c.execute("UPDATE entries SET decision='APPROVE', total_eur=total_eur+100 WHERE id=?", (entry_id,))
    c.commit()


def metrics(db: str | None = None) -> dict:
    rows = list_entries(db)
    blocked = [r for r in rows if r["event"] == "BLOCKED"]
    auto = [r for r in rows if r["event"] == "PAID" and r["actor"].startswith("agent")]
    asked = [r for r in rows if r["event"] == "ASKED_USER"]
    decided = len(auto) + len(asked)
    refunded = [r for r in rows if r["event"] == "REFUNDED"]
    return {
        "fraud_blocked_eur": round(sum(r["total_eur"] for r in blocked), 2),
        "blocked": len(blocked),
        "auto_approved": len(auto),
        "asked_user": len(asked),
        "friction_reduced_pct": round(100 * len(auto) / decided) if decided else 0,
        "refunded": len(refunded),
    }


def reset(db: str | None = None) -> None:
    c = _conn(db)
    c.execute("DELETE FROM entries")
    c.commit()
