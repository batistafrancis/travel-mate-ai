"""FastAPI application entrypoint with health checks and defensive middlware."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes_trips import router as trips_router
from app.core.config import get_settings
from app.core.exceptions import GuardrailViolationError, guardrail_exception_handler


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage startup and shutdown lifecycle hooks."""
    settings = get_settings()
    app.state.settings = settings
    yield


def create_application() -> FastAPI:
    """Construct and configure the FastAPI application instance."""
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.add_exception_handler(GuardrailViolationError, guardrail_exception_handler)

    @app.get("/health", tags=["Operations"])
    async def health_check() -> dict[str, str]:
        """Liveness probe endpoint for Cloud Run and Docker health checks."""
        return {
            "status": "healthy",
            "environment": settings.ENVIRONMENT,
            "model": settings.GEMINI_MODEL_NAME,
        }

    app.include_router(trips_router)

    return app


app = create_application()
