"""Signed spending mandates: the user's permission slip for an agent."""
from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone


@dataclass
class Mandate:
    mandate_id: str
    user_id: str
    agent_id: str
    max_total_eur: float
    max_per_item_eur: float
    allowed_categories: list[str]
    blocked_merchants: list[str] = field(default_factory=list)
    expires_at: str = ""          # ISO 8601, UTC
    signature: str = ""

    # ---- signing -------------------------------------------------------
    def _payload(self) -> bytes:
        data = asdict(self)
        data.pop("signature", None)
        return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()

    def sign(self, secret: str) -> "Mandate":
        self.signature = hmac.new(secret.encode(), self._payload(), hashlib.sha256).hexdigest()
        return self

    def verify(self, secret: str) -> bool:
        if not self.signature:
            return False
        expected = hmac.new(secret.encode(), self._payload(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, self.signature)

    # ---- helpers -------------------------------------------------------
    def is_expired(self, now: datetime | None = None) -> bool:
        if not self.expires_at:
            return False
        now = now or datetime.now(timezone.utc)
        return now >= datetime.fromisoformat(self.expires_at)

    def mandate_hash(self) -> str:
        return hashlib.sha256(self._payload() + self.signature.encode()).hexdigest()

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Mandate":
        return cls(**d)


def create_mandate(
    secret: str,
    max_total_eur: float,
    max_per_item_eur: float,
    allowed_categories: list[str],
    blocked_merchants: list[str] | None = None,
    valid_minutes: int = 120,
    user_id: str = "user-akash",
    agent_id: str = "shopping-agent-01",
) -> Mandate:
    expires = datetime.now(timezone.utc) + timedelta(minutes=valid_minutes)
    m = Mandate(
        mandate_id="mdt_" + uuid.uuid4().hex[:10],
        user_id=user_id,
        agent_id=agent_id,
        max_total_eur=float(max_total_eur),
        max_per_item_eur=float(max_per_item_eur),
        allowed_categories=sorted(allowed_categories),
        blocked_merchants=sorted(blocked_merchants or []),
        expires_at=expires.isoformat(),
    )
    return m.sign(secret)
