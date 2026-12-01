import base64
import hashlib
import hmac
import json

import pytest
from fastapi import HTTPException

from noplag_engine.api.deps import verify_token

SECRET = "test-secret-that-is-at-least-thirty-two-bytes"
TENANT = "00000000-0000-4000-8000-000000000001"


def make_token(claims):
    encoded = base64.urlsafe_b64encode(
        json.dumps(claims, separators=(",", ":")).encode()
    ).decode().rstrip("=")
    signature = hmac.new(
        SECRET.encode(), encoded.encode(), hashlib.sha256
    ).digest()
    signed = base64.urlsafe_b64encode(signature).decode().rstrip("=")
    return encoded + "." + signed


def claims(**updates):
    value = {
        "iss": "beenorax",
        "aud": "noplag-engine",
        "iat": 1000,
        "exp": 1300,
        "user_id": "user-123",
        "tenant_id": TENANT,
    }
    value.update(updates)
    return value


def test_valid_token_returns_identity(monkeypatch):
    monkeypatch.setenv("NOPLAG_AUTH_ISSUER", "beenorax")
    monkeypatch.setenv("NOPLAG_AUTH_AUDIENCE", "noplag-engine")
    identity = verify_token(make_token(claims()), SECRET, now=1100)
    assert identity.user_id == "user-123"
    assert str(identity.tenant_id) == TENANT


@pytest.mark.parametrize("updates", [
    {"exp": 999},
    {"iss": "other"},
    {"aud": "other"},
    {"user_id": ""},
    {"tenant_id": "not-a-uuid"},
    {"iat": 900, "exp": 1601},
])
def test_invalid_claims_are_rejected(monkeypatch, updates):
    monkeypatch.setenv("NOPLAG_AUTH_ISSUER", "beenorax")
    monkeypatch.setenv("NOPLAG_AUTH_AUDIENCE", "noplag-engine")
    with pytest.raises(HTTPException) as error:
        verify_token(make_token(claims(**updates)), SECRET, now=1100)
    assert error.value.status_code == 401


def test_tampered_token_is_rejected(monkeypatch):
    monkeypatch.setenv("NOPLAG_AUTH_ISSUER", "beenorax")
    monkeypatch.setenv("NOPLAG_AUTH_AUDIENCE", "noplag-engine")
    token = make_token(claims())
    with pytest.raises(HTTPException):
        verify_token(token[:-1] + ("A" if token[-1] != "A" else "B"), SECRET, now=1100)
