"""Authentication routes for researcher/admin access."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.models.database import get_db
from app.models.entities import User
from app.schemas.sources import AdminTokenRequest, AdminTokenResponse
from app.services.auth import create_access_token, ensure_users_seeded, verify_password

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/login", response_model=AdminTokenResponse)
def login(
    payload: AdminTokenRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AdminTokenResponse:
    """Authenticate an admin or researcher account and return a Bearer JWT."""
    ensure_users_seeded(db, settings)
    user = db.scalar(select(User).where(User.username == payload.username))
    if user is None or not verify_password(payload.password, user.auth_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CREDENTIALS", "message": "Invalid username or password."},
        )
    token = create_access_token(user, settings)
    return AdminTokenResponse(access_token=token, role=user.role)
