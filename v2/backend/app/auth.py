"""Authentication: verify Supabase-issued JWTs and map them to a local user.

The mobile app signs in with Google through Supabase Auth and sends the
Supabase access token as `Authorization: Bearer <token>`. We never see or
store passwords, OTPs or Google credentials.
"""

from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import record_event
from app.config import Settings, get_settings
from app.db import get_db
from app.models import User

_bearer = HTTPBearer(auto_error=False)

_UNAUTHORISED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Invalid or missing access token",
    headers={"WWW-Authenticate": "Bearer"},
)


@lru_cache
def _jwks_client(jwks_url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(jwks_url, cache_keys=True)


def decode_token(token: str, settings: Settings) -> dict:
    """Return verified JWT claims, or raise 401."""
    if settings.auth_dev_mode and token.startswith("dev:"):
        subject = token[len("dev:"):].strip()
        if not subject:
            raise _UNAUTHORISED
        return {"sub": subject}

    try:
        if settings.supabase_url:
            signing_key = _jwks_client(
                f"{settings.supabase_url}/auth/v1/.well-known/jwks.json"
            ).get_signing_key_from_jwt(token)
            return jwt.decode(
                token,
                signing_key.key,
                algorithms=["ES256", "RS256"],
                audience=settings.jwt_audience,
            )
        if settings.supabase_jwt_secret:
            return jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=["HS256"],
                audience=settings.jwt_audience,
            )
    except jwt.PyJWTError:
        raise _UNAUTHORISED from None

    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Authentication is not configured on this server",
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    """FastAPI dependency: the signed-in user (created on first sign-in)."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _UNAUTHORISED

    claims = decode_token(credentials.credentials, settings)
    subject = claims.get("sub")
    if not subject:
        raise _UNAUTHORISED

    user = db.scalar(select(User).where(User.auth_subject == subject))
    if user is None:
        user = User(auth_subject=subject, email=claims.get("email"))
        metadata = claims.get("user_metadata") or {}
        user.display_name = metadata.get("full_name") or metadata.get("name")
        db.add(user)
        db.flush()
        record_event(db, user.id, "user.created", "user", user.id)
        db.commit()
    return user
