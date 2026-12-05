"""Out-of-band approvals: a risky cart waits here until the user decides on their phone."""
from __future__ import annotations

import io
import json
import socket
import sqlite3
import time
import uuid

import config


def _conn() -> sqlite3.Connection:
    c = sqlite3.connect(config.AUDIT_DB, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS approvals (
        id TEXT PRIMARY KEY, created REAL, mandate_id TEXT, request TEXT, cart_json TEXT,
        total_eur REAL, reasons_json TEXT, status TEXT, decided_at REAL)""")
    return c


def create(mandate_id: str, request: str, cart: list[dict], total: float, reasons: list[str]) -> str:
    aid = uuid.uuid4().hex[:12]
    c = _conn()
    c.execute("INSERT INTO approvals VALUES (?,?,?,?,?,?,?,?,?)",
              (aid, time.time(), mandate_id, request, json.dumps(cart), total, json.dumps(reasons), "pending", None))
    c.commit()
    return aid


def get(aid: str) -> dict | None:
    r = _conn().execute("SELECT * FROM approvals WHERE id=?", (aid,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["cart"], d["reasons"] = json.loads(d.pop("cart_json")), json.loads(d.pop("reasons_json"))
    return d


def decide(aid: str, approved: bool) -> bool:
    c = _conn()
    cur = c.execute("UPDATE approvals SET status=?, decided_at=? WHERE id=? AND status='pending'",
                    ("approved" if approved else "rejected", time.time(), aid))
    c.commit()
    return cur.rowcount == 1


def lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "localhost"
    finally:
        s.close()


def approval_url(aid: str, port: int = 8501) -> str:
    base = config.PUBLIC_BASE_URL or f"http://{lan_ip()}:{port}"
    return f"{base.rstrip('/')}/?approve={aid}"


def qr_png(url: str) -> bytes:
    import qrcode

    img = qrcode.make(url, box_size=8, border=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
