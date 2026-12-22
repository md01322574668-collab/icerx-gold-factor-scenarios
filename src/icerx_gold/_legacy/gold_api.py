"""FastAPI application: interactive docs, validated JSON and provenance-aware CSV."""

from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware

from icerx_gold.api import install_goldmind

from .gold_cache import Repository
from .gold_models import Month, QualityReport, Report, Source, Window
from .gold_provider import DataUnavailable
from .gold_service import EmptyWindow, export_csv, quality_report, report, repository
from .gold_workbench.endpoints import install_workbench

Months = Annotated[int, Query(ge=3, le=600)]


def create_app(store: Repository | None = None, *, edition_path: Path | None = None) -> FastAPI:
    store = store if store is not None else repository()
    app = FastAPI(
        title="icerx Gold and Commodity Comparison",
        version="2.2.0",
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

    def window(start: Month | None = None, end: Month | None = None, months: Months = 24) -> Window:
        return Window(start=start, end=end, months=months)

    def read_data(offline: bool):
        try:
            return store.get(offline=offline)
        except DataUnavailable as exc:
            raise HTTPException(503, str(exc), headers={"Retry-After": "60"}) from exc

    def read_report(query: Window, offline: bool) -> Report:
        try:
            return report(read_data(offline), query)
        except EmptyWindow as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/")
    def index():
        return {
            "service": app.title,
            "docs": "/docs",
            "openapi": "/openapi.json",
            "source": "/api/v1/source",
            "report": "/api/v1/report",
            "csv": "/api/v1/report.csv",
            "quality": "/api/v1/quality",
            "workbench": "/workbench/",
            "comparison": "/api/v2/compare",
            "goldmind": "/api/v2/capabilities",
            "hypothetical_scenarios": "/api/v2/scenarios/simulate",
            "limitations": "Descriptive monthly comparison, not forecasts or investment advice",
        }

    @app.get("/health")
    def health():
        return {"status": "ok", "probe": "process only; use /api/v1/source for source validation"}

    @app.get("/api/v1/source", response_model=Source)
    def source(offline: bool = False):
        return read_data(offline).source

    @app.get("/api/v1/report", response_model=Report)
    def history(query: Annotated[Window, Depends(window)], offline: bool = False):
        return read_report(query, offline)

    @app.get("/api/v1/quality", response_model=QualityReport)
    def quality(query: Annotated[Window, Depends(window)], offline: bool = False):
        """Audit quote, adjacent-return and paired-return availability by calendar month."""
        try:
            return quality_report(read_data(offline), query)
        except EmptyWindow as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/api/v1/report.csv")
    def csv_export(query: Annotated[Window, Depends(window)], offline: bool = False):
        return Response(
            export_csv(read_report(query, offline)),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="pink-sheet-comparison.csv"'},
        )

    install_workbench(app, store)
    install_goldmind(app, edition_path=edition_path)
    return app


app = create_app()
