from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from collections.abc import Mapping
from typing import Any


class InvalidTicket(ValueError):
    """The download ticket is malformed or has an invalid signature."""


class ExpiredTicket(InvalidTicket):
    """The download ticket is valid but has expired."""


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


class TicketSigner:
    """Create and verify short-lived, authenticated download tickets."""

    def __init__(self, secret_key: str | bytes) -> None:
        self._key = secret_key.encode("utf-8") if isinstance(secret_key, str) else secret_key
        if len(self._key) < 32:
            raise ValueError("secret_key must contain at least 32 bytes")

    def sign(self, claims: Mapping[str, Any], ttl_seconds: int) -> str:
        payload = dict(claims)
        payload.update({"exp": int(time.time()) + ttl_seconds, "nonce": secrets.token_urlsafe(16)})
        encoded = _b64encode(
            json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        )
        signature = hmac.new(self._key, encoded.encode("ascii"), hashlib.sha256).digest()
        return f"{encoded}.{_b64encode(signature)}"

    def verify(self, ticket: str) -> dict[str, Any]:
        try:
            encoded, supplied_signature = ticket.split(".", 1)
            expected_signature = hmac.new(
                self._key, encoded.encode("ascii"), hashlib.sha256
            ).digest()
            if not hmac.compare_digest(_b64decode(supplied_signature), expected_signature):
                raise InvalidTicket("Invalid ticket signature")
            claims = json.loads(_b64decode(encoded))
        except (ValueError, UnicodeError) as exc:
            if isinstance(exc, InvalidTicket):
                raise
            raise InvalidTicket("Malformed download ticket") from exc
        if not isinstance(claims, dict) or not isinstance(claims.get("exp"), int):
            raise InvalidTicket("Malformed download ticket claims")
        if claims["exp"] <= int(time.time()):
            raise ExpiredTicket("Download ticket has expired")
        if not isinstance(claims.get("provider"), str) or not isinstance(claims.get("nonce"), str):
            raise InvalidTicket("Malformed download ticket claims")
        return claims
