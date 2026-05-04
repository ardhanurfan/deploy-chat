"""
Google Chat Bearer token validation using Google's public JWKS.
Every incoming request must carry an Authorization: Bearer <token> header.
The token is a Google-signed JWT whose 'aud' claim equals the GCP project number
and whose 'iss' claim is 'chat@system.gserviceaccount.com'.
"""
import httpx
from jose import jwt, JWTError
from fastapi import HTTPException, Request
from app.config import get_settings

GOOGLE_CHAT_JWKS_URL = "https://www.googleapis.com/service_accounts/v1/jwk/chat@system.gserviceaccount.com"
EXPECTED_ISSUER = "chat@system.gserviceaccount.com"

_jwks_cache: dict | None = None


async def _get_jwks() -> dict:
    global _jwks_cache
    if _jwks_cache is None:
        async with httpx.AsyncClient() as client:
            resp = await client.get(GOOGLE_CHAT_JWKS_URL, timeout=10)
            resp.raise_for_status()
            _jwks_cache = resp.json()
    return _jwks_cache


async def verify_google_chat_token(request: Request) -> dict:
    """
    Extract and verify the Google Chat Bearer token.
    Returns the decoded JWT claims on success.
    Raises HTTP 401 on failure.
    """
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")

    token = auth_header.removeprefix("Bearer ").strip()

    # Google Chat sets 'aud' to the numeric GCP project number
    expected_audience = get_settings().google_chat_project_number

    try:
        jwks = await _get_jwks()
        claims = jwt.decode(
            token,
            jwks,
            algorithms=["RS256"],
            audience=expected_audience,
            issuer=EXPECTED_ISSUER,
        )
        return claims
    except JWTError as exc:
        raise HTTPException(status_code=401, detail=f"Token validation failed: {exc}")
