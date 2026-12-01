"""Verified Beenorax-to-Noplag service authentication."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from noplag_engine.db import get_sessionmaker

DEFAULT_TENANT_ID = UUID("00000000-0000-4000-8000-000000000001")


@dataclass(frozen=True)
class Identity:
    user_id: str
    tenant_id: UUID


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing authentication token",
        headers={"WWW-Authenticate": "Bearer"},
    )


def verify_token(token: str, secret: str, *, now: int | None = None) -> Identity:
    """Verify base64url(JSON).base64url(HMAC-SHA256(encoded_payload))."""
    try:
        encoded, supplied_signature = token.split(".", 1)
        expected = hmac.new(
            secret.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256
        ).digest()
        signature = base64.urlsafe_b64decode(
            supplied_signature + "=" * (-len(supplied_signature) % 4)
        )
        if not hmac.compare_digest(expected, signature):
            raise ValueError("signature mismatch")

        payload_bytes = base64.urlsafe_b64decode(
            encoded + "=" * (-len(encoded) % 4)
        )
        claims = json.loads(payload_bytes)
        current = int(time.time()) if now is None else now

        issued = int(claims["iat"])
        expires = int(claims["exp"])
        if claims.get("iss") != os.environ.get("NOPLAG_AUTH_ISSUER", "beenorax"):
            raise ValueError("invalid issuer")
        if claims.get("aud") != os.environ.get("NOPLAG_AUTH_AUDIENCE", "noplag-engine"):
            raise ValueError("invalid audience")
        if issued > current + 60 or expires <= current:
            raise ValueError("expired or not yet valid")
        if expires <= issued or expires - issued > 600:
            raise ValueError("invalid token lifetime")

        user_id = claims["user_id"]
        if not isinstance(user_id, str) or not user_id.strip() or len(user_id) > 256:
            raise ValueError("invalid user")
        tenant_id = UUID(str(claims["tenant_id"]))
        return Identity(user_id=user_id, tenant_id=tenant_id)
    except Exception as exc:
        raise _unauthorized() from exc


def require_identity(
    authorization: str | None = Header(default=None),
) -> Identity:
    secret = os.environ.get("NOPLAG_AUTH_SECRET", "")
    if len(secret.encode("utf-8")) < 32 or not authorization:
        raise _unauthorized()
    scheme, separator, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not separator or not token.strip():
        raise _unauthorized()
    return verify_token(token.strip(), secret)


async def get_tenant_id(
    identity: Identity = Depends(require_identity),
) -> UUID:
    """Tenant identity comes only from the verified Beenorax token."""
    return identity.tenant_id


async def get_session() -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker()() as session:
        yield session
