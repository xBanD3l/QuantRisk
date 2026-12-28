from __future__ import annotations

import os
from functools import lru_cache

import jwt
from fastapi import Header, HTTPException

# Public project address. Override with SUPABASE_URL to point at another project.
DEFAULT_SUPABASE_URL = "https://pqbloqmijkwlsvztwizc.supabase.co"
ASYMMETRIC_ALGORITHMS = ("ES256", "RS256")


def supabase_url() -> str:
    return (os.getenv("SUPABASE_URL") or DEFAULT_SUPABASE_URL).rstrip("/")


def _jwt_secret() -> str | None:
    return os.getenv("SUPABASE_JWT_SECRET") or os.getenv("JWT_SECRET")


@lru_cache
def _jwks_client(base_url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{base_url}/auth/v1/.well-known/jwks.json", cache_keys=True, lifespan=600, timeout=5)


def bearer_token(authorization: str | None) -> str | None:
    if not authorization or not authorization.startswith("Bearer "):
        return None
    return authorization[7:].strip() or None


def _decode(token: str) -> dict:
    header = jwt.get_unverified_header(token)
    algorithm = header.get("alg")

    if algorithm in ASYMMETRIC_ALGORITHMS:
        base_url = supabase_url()
        signing_key = _jwks_client(base_url).get_signing_key_from_jwt(token)
        return jwt.decode(
            token,
            signing_key.key,
            algorithms=list(ASYMMETRIC_ALGORITHMS),
            audience="authenticated",
            issuer=f"{base_url}/auth/v1",
            options={"require": ["exp", "sub"]},
            leeway=10,
        )

    secret = _jwt_secret()
    if algorithm == "HS256" and secret:
        return jwt.decode(token, secret, algorithms=["HS256"], audience="authenticated")

    raise jwt.InvalidAlgorithmError("Unsupported token algorithm.")


def verify_supabase_token(authorization: str | None) -> str | None:
    """Return the user id from a verified Supabase access token, or None if signed out."""
    token = bearer_token(authorization)
    if not token:
        return None

    try:
        payload = _decode(token)
    except jwt.PyJWKClientConnectionError:
        raise
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired session.") from exc

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="Invalid session payload.")
    return str(user_id)


def get_user_id(authorization: str | None = Header(default=None)) -> str | None:
    """For endpoints that also work signed out."""
    try:
        return verify_supabase_token(authorization)
    except jwt.PyJWKClientConnectionError:
        # Signing keys are unreachable, so treat the caller as signed out.
        return None


def require_user_id(authorization: str | None = Header(default=None)) -> str:
    try:
        user_id = verify_supabase_token(authorization)
    except jwt.PyJWKClientConnectionError as exc:
        raise HTTPException(status_code=503, detail="Sign-in check is temporarily unavailable.") from exc
    if not user_id:
        raise HTTPException(status_code=401, detail="Authentication required.")
    return user_id
