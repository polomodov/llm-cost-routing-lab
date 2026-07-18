"""Stable identities for a logical request.

Both functions here are deterministic on purpose.

``request_hash`` is what makes idempotency safe rather than dangerous: a replay
carrying a known key but a *different* body must be rejected, not served from
the first request's reservation. Comparing hashes is how that check is made.

``trace_id`` is derived rather than random so that a replay reports the same
trace, and so ``make demo`` produces byte-identical output on a second run. A
random id would hide accumulated-state bugs behind noise that always looks
different anyway.
"""

from __future__ import annotations

import hashlib
import json

from gateway.models import GenerateRequest

# Crockford base32, the ULID alphabet: no I, L, O or U.
_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_TRACE_ID_LENGTH = 26


def request_hash(request: GenerateRequest) -> str:
    """Canonical hash of the request body.

    Every field is included. ``idempotency_key`` is part of the identity, not
    part of the payload, so it is excluded -- otherwise the "same key, different
    body" check could never fire.
    """
    payload = request.model_dump(mode="json", exclude={"idempotency_key"})
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _base32(value: int, length: int) -> str:
    digits: list[str] = []
    for _ in range(length):
        digits.append(_CROCKFORD[value & 31])
        value >>= 5
    return "".join(reversed(digits))


def trace_id(tenant_id: str, idempotency_key: str) -> str:
    """ULID-shaped identifier, derived from the logical request identity."""
    digest = hashlib.sha256(f"{tenant_id}\x00{idempotency_key}".encode()).hexdigest()
    return _base32(int(digest[:32], 16), _TRACE_ID_LENGTH)
