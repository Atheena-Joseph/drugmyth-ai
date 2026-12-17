"""FastAPI application entrypoint."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.admin import router as admin_router
from app.api.auth import router as auth_router
from app.api.evaluations import router as evaluations_router
from app.api.health import router as health_router
from app.api.posts import router as posts_router
from app.api.products import router as products_router
from app.api.sources import router as sources_router
from app.api.verify import router as verify_router
from app.config import get_settings
from app.models.database import Base, get_engine, get_session_factory
from app.services.auth import ensure_users_seeded
from app.services.runtime import get_runtime, seed_default_corpus_if_empty


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize database tables, default accounts, and fixture corpus cleanly."""
    settings = get_settings()
    Base.metadata.create_all(bind=get_engine())
    factory = get_session_factory()
    runtime = get_runtime()
    with factory() as db:
        ensure_users_seeded(db, settings)
        seed_default_corpus_if_empty(db, runtime)
    yield


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Multilingual, knowledge-graph-enhanced multi-agent RAG framework "
            "for drug-related misinformation verification."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Authorization", "X-Access-Token"],
    )

    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(verify_router)
    app.include_router(sources_router)
    app.include_router(admin_router)
    app.include_router(evaluations_router)
    app.include_router(products_router)
    app.include_router(posts_router)
    return app


app = create_app()
