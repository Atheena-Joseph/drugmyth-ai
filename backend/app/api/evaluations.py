"""Public read-only endpoints for recorded real experiment results."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.admin import to_eval_response
from app.models.database import get_db
from app.models.entities import EvaluationRun
from app.schemas.sources import EvaluationRunResponse

router = APIRouter(prefix="/api/v1/evaluations", tags=["evaluations"])


@router.get("", response_model=list[EvaluationRunResponse])
def list_recorded_evaluations(
    db: Annotated[Session, Depends(get_db)],
) -> list[EvaluationRunResponse]:
    """Return recorded real evaluation runs (empty list if none have run yet)."""
    rows = db.scalars(
        select(EvaluationRun).order_by(EvaluationRun.created_at.desc()).limit(50)
    ).all()
    return [to_eval_response(r) for r in rows]
