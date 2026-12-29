from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .ai import GeminiClient
from .analyzers.service import fail_interrupted_runs
from .api import (
    ai,
    ai_usage,
    citations,
    claims,
    documents,
    guides,
    literature,
    overview,
    profiles,
    system,
)
from .config import Settings, get_settings
from .db import create_schema, make_engine
from .models import Base
from .sources import SourceClient


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.engine = make_engine(settings.database_url)
        create_schema(app.state.engine, Base.metadata)
        fail_interrupted_runs(app.state.engine)
        yield
        app.state.engine.dispose()

    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.state.settings = settings
    app.state.make_source_client = lambda: SourceClient(
        settings.crossref_mailto, settings.openalex_api_key.get_secret_value()
    )
    app.state.make_ai_client = lambda: GeminiClient(
        settings.gemini_api_key.get_secret_value(), settings.gemini_model
    )
    # Başka bir sitenin alan adını bu bilgisayara yönlendirip belgeleri okumasını engeller.
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
    )
    app.include_router(system.router, prefix="/api")
    app.include_router(documents.router, prefix="/api")
    app.include_router(citations.router, prefix="/api")
    app.include_router(profiles.router, prefix="/api")
    app.include_router(guides.router, prefix="/api")
    app.include_router(ai.router, prefix="/api")
    app.include_router(ai_usage.router, prefix="/api")
    app.include_router(claims.router, prefix="/api")
    app.include_router(overview.router, prefix="/api")
    app.include_router(literature.router, prefix="/api")
    return app


app = create_app()
