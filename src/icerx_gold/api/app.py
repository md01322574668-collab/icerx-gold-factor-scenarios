"""Application factory and router assembly for the canonical HTTP entry point."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from icerx_gold.domain.exceptions import EditionNotFoundError, ProviderFetchError

from .deps import configure_dependencies
from .routers import editions, factors, health, research, scenarios


def new_app() -> FastAPI:
    """Construct the shared application, with the original local-only CORS policy."""
    app = FastAPI(
        title="icerx Gold and Commodity Comparison",
        version="3.0.0",
        description=(
            "Historical monthly comparables from the World Bank Pink Sheet. "
            "Correlations are descriptive and not forecasts or trading signals."
        ),
    )

    # Only local development origins; production uses the same-origin web proxy.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
        ],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        allow_credentials=False,
    )

    return app


def install_goldmind(app: FastAPI, *, edition_path: Path | None = None) -> None:
    """Register additive endpoints, preserving the v1/v2 historical interface."""
    configure_dependencies(app, edition_path)

    @app.exception_handler(ProviderFetchError)
    async def provider_unavailable(_request: Request, _error: ProviderFetchError):
        return JSONResponse(status_code=503, content={"detail": "Selected provider is unavailable."})

    @app.exception_handler(EditionNotFoundError)
    async def edition_not_found(_request: Request, _error: EditionNotFoundError):
        return JSONResponse(status_code=404, content={"detail": "Edition does not exist."})

    @app.exception_handler(sqlite3.Error)
    async def storage_unavailable(_request: Request, _error: sqlite3.Error):
        return JSONResponse(status_code=503, content={"detail": "Local storage is unavailable."})

    for router in (health.router, factors.router, scenarios.router, editions.router, research.router):
        app.include_router(router)


def create_app(store=None, *, edition_path: Path | None = None) -> FastAPI:
    """Serve GoldMind and the backwards-compatible historical API in one app.

    The historical factory installs the old route set on new_app() above,
    then installs the modular GoldMind routers. The lazy import prevents an
    import cycle while retaining the old public factory and app object.
    """
    from icerx_gold._legacy.gold_api import create_app as create_combined_app

    return create_combined_app(store, edition_path=edition_path)
