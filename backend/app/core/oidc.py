"""Logowanie przez Entra ID (OpenID Connect, Authorization Code + PKCE) - bez nowych bibliotek"""

import base64
import hashlib
import json
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

from jose import JWTError, jwt

from app.core.config import settings

AUTHORITY = "https://login.microsoftonline.com"
SCOPE = "openid profile email"
JWKS_TTL_SECONDS = 3600

_jwks_cache: dict = {"keys": None, "fetched": 0.0}


class OIDCError(Exception):
    """Błąd logowania przez Microsoft (komunikat trafia tylko do logów)."""


def is_configured() -> bool:
    return all([
        settings.AZURE_TENANT_ID,
        settings.AZURE_CLIENT_ID,
        settings.AZURE_CLIENT_SECRET,
        settings.AZURE_REDIRECT_URI,
    ])


def _http(url: str, data: Optional[dict] = None) -> dict:
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:300]
        raise OIDCError(f"HTTP {e.code} z {urllib.parse.urlparse(url).path}: {detail}")
    except Exception as e:
        raise OIDCError(f"Błąd połączenia z Microsoft: {type(e).__name__}")


def new_login_state():
    """Zwraca (state, nonce, verifier, challenge) dla jednego logowania."""
    state = secrets.token_urlsafe(24)
    nonce = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(64)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .rstrip(b"=")
        .decode()
    )
    return state, nonce, verifier, challenge


def build_authorize_url(state: str, nonce: str, challenge: str) -> str:
    params = {
        "client_id": settings.AZURE_CLIENT_ID,
        "response_type": "code",
        "redirect_uri": settings.AZURE_REDIRECT_URI,
        "response_mode": "query",
        "scope": SCOPE,
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    return (
        f"{AUTHORITY}/{settings.AZURE_TENANT_ID}/oauth2/v2.0/authorize?"
        + urllib.parse.urlencode(params)
    )


def exchange_code(code: str, verifier: str) -> dict:
    return _http(
        f"{AUTHORITY}/{settings.AZURE_TENANT_ID}/oauth2/v2.0/token",
        {
            "client_id": settings.AZURE_CLIENT_ID,
            "client_secret": settings.AZURE_CLIENT_SECRET,
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": settings.AZURE_REDIRECT_URI,
            "code_verifier": verifier,
            "scope": SCOPE,
        },
    )


def _get_jwks(force: bool = False) -> list:
    now = time.time()
    if force or not _jwks_cache["keys"] or now - _jwks_cache["fetched"] > JWKS_TTL_SECONDS:
        data = _http(f"{AUTHORITY}/{settings.AZURE_TENANT_ID}/discovery/v2.0/keys")
        _jwks_cache["keys"] = data["keys"]
        _jwks_cache["fetched"] = now
    return _jwks_cache["keys"]


def validate_id_token(id_token: str, nonce: str) -> dict:
    """Sprawdza podpis, wystawcę, odbiorcę, ważność, nonce i tenant. Zwraca claims."""
    try:
        header = jwt.get_unverified_header(id_token)
    except JWTError:
        raise OIDCError("Nieprawidłowy format tokenu")

    kid = header.get("kid")
    key = next((k for k in _get_jwks() if k.get("kid") == kid), None)
    if key is None:  # Microsoft mógł zrotować klucze
        key = next((k for k in _get_jwks(force=True) if k.get("kid") == kid), None)
    if key is None:
        raise OIDCError("Nieznany klucz podpisu tokenu")

    try:
        claims = jwt.decode(
            id_token,
            key,
            algorithms=["RS256"],
            audience=settings.AZURE_CLIENT_ID,
            issuer=f"{AUTHORITY}/{settings.AZURE_TENANT_ID}/v2.0",
            options={"verify_at_hash": False},
        )
    except JWTError as e:
        raise OIDCError(f"Token odrzucony: {e}")

    if not secrets.compare_digest(str(claims.get("nonce", "")), nonce):
        raise OIDCError("Nieprawidłowy nonce")
    if str(claims.get("tid", "")).lower() != settings.AZURE_TENANT_ID.lower():
        raise OIDCError("Nieprawidłowy tenant")
    if not claims.get("oid"):
        raise OIDCError("Brak identyfikatora oid w tokenie")
    return claims