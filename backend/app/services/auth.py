"""Authentication, password hashing, and least-privilege RBAC."""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.models.entities import User

_bearer = HTTPBearer(auto_error=False)


class AuthenticatedActor(BaseModel):
    """Decoded authenticated user identity."""

    user_id: str
    username: str
    role: str


def hash_password(password: str) -> str:
    """Hash password using PBKDF2-HMAC-SHA256 with random salt."""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify password against PBKDF2-HMAC-SHA256 hash."""
    try:
        algo, salt, expected_hex = stored_hash.split("$", 2)
    except ValueError:
        return False
    if algo != "pbkdf2_sha256":
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return hmac.compare_digest(dk.hex(), expected_hex)


def ensure_default_users(db: Session, settings: Settings) -> None:
    """Ensure configured admin account and a standard demo researcher account exist."""
    admin = db.scalar(select(User).where(User.username == settings.admin_username))
    if admin is None:
        db.add(
            User(
                id="usr_admin",
                username=settings.admin_username,
                role="admin",
                auth_hash=hash_password(settings.admin_password),
            )
        )
    demo = db.scalar(select(User).where(User.username == "researcher"))
    if demo is None:
        db.add(
            User(
                id="usr_researcher",
                username="researcher",
                role="user",
                auth_hash=hash_password("researcher-dev-password"),
            )
        )
    db.commit()


def create_access_token(user: User, settings: Settings, expires_minutes: int = 120) -> str:
    """Create signed JWT access token."""
    now = datetime.now(UTC)
    payload = {
        "sub": user.id,
        "username": user.username,
        "role": user.role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    return str(jwt.encode(payload, settings.admin_jwt_secret, algorithm="HS256"))


def get_optional_actor(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthenticatedActor | None:
    """Return authenticated actor if valid Bearer token provided, else None."""
    if creds is None:
        return None
    try:
        decoded = jwt.decode(
            creds.credentials,
            settings.admin_jwt_secret,
            algorithms=["HS256"],
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_TOKEN", "message": "Invalid or expired authentication token."},
        ) from exc

    return AuthenticatedActor(
        user_id=str(decoded["sub"]),
        username=str(decoded["username"]),
        role=str(decoded["role"]),
    )


def require_authenticated_actor(
    actor: Annotated[AuthenticatedActor | None, Depends(get_optional_actor)],
) -> AuthenticatedActor:
    """Require any authenticated user."""
    if actor is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "AUTH_REQUIRED", "message": "Authentication is required."},
        )
    return actor


def require_admin(
    actor: Annotated[AuthenticatedActor, Depends(require_authenticated_actor)],
) -> AuthenticatedActor:
    """Require least-privilege admin role."""
    if actor.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN", "message": "Administrator privileges are required."},
        )
    return actor


def ensure_users_seeded(db: Session, settings: Settings) -> None:
    """Public alias for seeding default users safely."""
    ensure_default_users(db, settings)
