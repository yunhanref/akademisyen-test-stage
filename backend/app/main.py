from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .api import documents, system
from .config import Settings, get_settings
from .db import create_schema, make_engine
from .models import Base


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.engine = make_engine(settings.database_url)
        create_schema(app.state.engine, Base.metadata)
        yield
        app.state.engine.dispose()

    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.state.settings = settings
    # Başka bir sitenin alan adını bu bilgisayara yönlendirip belgeleri okumasını engeller.
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
    )
    app.include_router(system.router, prefix="/api")
    app.include_router(documents.router, prefix="/api")
    return app


app = create_app()
