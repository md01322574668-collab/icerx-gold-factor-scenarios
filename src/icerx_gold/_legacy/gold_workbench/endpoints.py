"""Public v2 command and HTTP read endpoints; v1 service remains unchanged."""

from argparse import ArgumentParser
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Response
from fastapi.staticfiles import StaticFiles

from ..gold_models import Month
from ..gold_provider import DataUnavailable, WorldBankProvider
from ..gold_service import repository
from .compare import (
    DEFAULT_A,
    DEFAULT_B,
    Bounds,
    ComparisonError,
    ComparisonReport,
    DataEdition,
    compare_periods,
    comparison_csv,
)
from .editions import from_dataset, frozen_edition

Lookup = Literal["frozen", "current", "cache-only"]


def install_workbench(app: FastAPI, store) -> None:
    def edition(mode: Lookup):
        try:
            return (
                frozen_edition()
                if mode == "frozen"
                else from_dataset(store.get(offline=mode == "cache-only"), mode)
            )
        except (DataUnavailable, OSError, ValueError) as exc:
            detail = (
                "No usable frozen edition. Run gold-factor-freeze once with network access, or choose a different source mode explicitly."
                if mode == "frozen"
                else "Requested source mode is unavailable; no alternate edition was substituted."
            )
            raise HTTPException(503, detail, headers={"Retry-After": "60"}) from exc

    def comparison(mode: Lookup, a_start: Month, a_end: Month, b_start: Month, b_end: Month):
        try:
            return compare_periods(
                edition(mode), Bounds(start=a_start, end=a_end), Bounds(start=b_start, end=b_end)
            )
        except ComparisonError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/api/v2/edition", response_model=DataEdition)
    def edition_meta(mode: Lookup = "frozen"):
        """Get provenance and available month bounds for the explicitly requested mode."""
        return edition(mode).edition

    @app.get("/api/v2/compare", response_model=ComparisonReport)
    def compare_json(
        mode: Lookup = "frozen",
        a_start: Month = DEFAULT_A.start,
        a_end: Month = DEFAULT_A.end,
        b_start: Month = DEFAULT_B.start,
        b_end: Month = DEFAULT_B.end,
    ):
        """Compare two historical, disjoint windows of equal calendar length."""
        return comparison(mode, a_start, a_end, b_start, b_end)

    @app.get("/api/v2/compare.csv")
    def compare_csv(
        mode: Lookup = "frozen",
        a_start: Month = DEFAULT_A.start,
        a_end: Month = DEFAULT_A.end,
        b_start: Month = DEFAULT_B.start,
        b_end: Month = DEFAULT_B.end,
    ):
        result = comparison(mode, a_start, a_end, b_start, b_end)
        return Response(
            comparison_csv(result),
            media_type="text/csv",
            headers={
                "Content-Disposition": 'attachment; filename="icerx-historical-comparison.csv"',
                "Cache-Control": "no-store",
            },
        )

    app.mount(
        "/workbench", StaticFiles(directory=Path(__file__).parent / "assets", html=True), name="workbench"
    )


def cli() -> None:
    parser = ArgumentParser(description="Compare two equal-length historical benchmark windows.")
    parser.add_argument(
        "--mode", choices=["frozen", "current", "cache-only", "local-workbook"], default="frozen"
    )
    parser.add_argument("--snapshot", type=Path, help="Source workbook for --mode local-workbook only")
    parser.add_argument("--cache", type=Path, help="Override the cache file for current or cache-only")
    parser.add_argument("--a-start", default=DEFAULT_A.start)
    parser.add_argument("--a-end", default=DEFAULT_A.end)
    parser.add_argument("--b-start", default=DEFAULT_B.start)
    parser.add_argument("--b-end", default=DEFAULT_B.end)
    parser.add_argument("--csv", action="store_true", help="Export monthly values and provenance as CSV")
    args = parser.parse_args()
    if (args.mode == "local-workbook") != bool(args.snapshot):
        parser.error("--mode local-workbook requires --snapshot; other modes do not accept it.")
    try:
        if args.mode == "frozen":
            data = frozen_edition()
        elif args.mode == "local-workbook":
            data = from_dataset(WorldBankProvider().local(args.snapshot), args.mode)
        else:
            data = from_dataset(repository(args.cache).get(offline=args.mode == "cache-only"), args.mode)
        result = compare_periods(
            data, Bounds(start=args.a_start, end=args.a_end), Bounds(start=args.b_start, end=args.b_end)
        )
    except (DataUnavailable, OSError, ValueError) as exc:
        parser.exit(2, f"Comparison unavailable: {exc}\n")
    print(
        comparison_csv(result) if args.csv else result.model_dump_json(indent=2), end="" if args.csv else "\n"
    )
