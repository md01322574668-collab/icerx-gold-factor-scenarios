"""GoldMind's offline-first research and local application commands."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from datetime import date
from ipaddress import ip_address
from pathlib import Path
from typing import Annotated, Any, Literal

import typer
from pydantic import BaseModel, ValidationError
from rich import box
from rich.console import Console
from rich.table import Table

from icerx_gold.domain.research import ContextMode, Language
from icerx_gold.scenarios import ScenarioRequest, ScenarioResult, simulate

from ._local import edition_path, open_edition_store, read_json_bytes, scorecard_observations_path

app = typer.Typer(
    help="GoldMind: local gold scenarios and reproducible research. No trading or price predictions.",
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_enable=False,
)
console = Console()
JsonFlag = Annotated[bool, typer.Option("--json", help="Output one machine-readable JSON result.")]
Input = Annotated[Path | None, typer.Option("--input", help="Bounded local ScenarioRequest JSON.")]
Store = Annotated[Path | None, typer.Option("--store", help="Local scenario edition database path.")]


def _stop(message: str, status: int = 2) -> None:
    typer.echo(message, err=True)
    raise typer.Exit(status)


def _invalid(exc: ValidationError) -> None:
    # Report fields and the documented reason code without echoing entire untrusted inputs.
    errors = [
        (".".join(map(str, issue["loc"])) or "request") + ": " + issue["type"] for issue in exc.errors()
    ]
    _stop("Invalid input: " + "; ".join(errors[:8]))


def _request(path: Path | None, **overrides: object) -> ScenarioRequest:
    choices = {key: value for key, value in overrides.items() if value is not None}
    if path is not None and choices:
        _stop("Use either --input or simulation flags, not both.")
    try:
        if path is not None:
            return ScenarioRequest.model_validate_json(read_json_bytes(path))
        return ScenarioRequest.model_validate(choices)
    except ValidationError as exc:
        _invalid(exc)
    except (OSError, ValueError) as exc:
        _stop(f"Scenario request could not be opened: {exc}")
    raise AssertionError("unreachable")


def _payload(value: BaseModel | dict[str, Any]) -> dict:
    return value.model_dump(mode="json") if isinstance(value, BaseModel) else value


def _emit(value: BaseModel | dict[str, Any], as_json: bool, summary: str) -> None:
    data = _payload(value)
    if as_json:
        # ASCII-safe JSON remains valid Unicode after parsing, including under Windows CP1252 redirection.
        typer.echo(json.dumps(data, ensure_ascii=True, separators=(",", ":"), allow_nan=False))
    else:
        console.print(summary, markup=False, highlight=False)
        console.print_json(data=data)


@app.command("simulate")
def simulate_command(
    input_path: Input = None,
    base_price: Annotated[float | None, typer.Option("--base-price")] = None,
    base_mode: Annotated[
        str | None, typer.Option("--base-mode", help="hypothetical or operator_assumption (not observed).")
    ] = None,
    horizon_months: Annotated[int | None, typer.Option("--months")] = None,
    annual_drift_pct: Annotated[float | None, typer.Option("--drift-pct")] = None,
    annual_volatility_pct: Annotated[float | None, typer.Option("--volatility-pct")] = None,
    paths: Annotated[int | None, typer.Option("--paths")] = None,
    seed: Annotated[int | None, typer.Option("--seed")] = None,
    as_json: JsonFlag = False,
) -> None:
    """Run the seeded scenario. Input prices and factor shocks are assumptions."""
    request = _request(
        input_path,
        base_price=base_price,
        base_mode=base_mode,
        horizon_months=horizon_months,
        annual_drift_pct=annual_drift_pct,
        annual_volatility_pct=annual_volatility_pct,
        paths=paths,
        seed=seed,
    )
    try:
        result = simulate(request)
    except (ValueError, ArithmeticError):
        _stop("The bounded scenario could not be evaluated.")
    _emit(result, as_json, "Hypothetical scenario, not a market observation or investment advice.")


@app.command()
def freeze(
    run_path: Annotated[Path, typer.Argument(help="ScenarioResult JSON emitted by simulate --json.")],
    store: Store = None,
    as_json: JsonFlag = False,
) -> None:
    """Verify and freeze a local deterministic scenario result by content hash."""
    try:
        stored = ScenarioResult.model_validate_json(read_json_bytes(run_path))
        result = open_edition_store(store).freeze(stored)
    except ValidationError as exc:
        _invalid(exc)
    except (ValueError, OSError, sqlite3.Error):
        _stop("The scenario edition could not be verified or saved.")
    _emit(result, as_json, "Frozen local scenario edition (not a price observation).")


@app.command()
def compare(
    from_edition: Annotated[str, typer.Argument(help="First local edition ID.")],
    to_edition: Annotated[str, typer.Argument(help="Second local edition ID.")],
    store: Store = None,
    as_json: JsonFlag = False,
) -> None:
    """Compare two previously frozen scenario editions from the chosen local store."""
    if not edition_path(store).is_file():
        _stop("Local scenario archive does not exist.")
    try:
        result = open_edition_store(store, read_only=True).compare(from_edition, to_edition)
    except KeyError:
        _stop("One or both local scenario editions were not found.")
    except (ValueError, OSError, sqlite3.Error):
        _stop("Scenario editions could not be compared.")
    _emit(result, as_json, "Local scenario comparison. Check basis and limits before interpreting it.")


@app.command("register-forecast")
def register_forecast_command(
    edition_id: Annotated[str, typer.Argument(help="Verified frozen operator-assumption edition ID.")],
    origin: Annotated[str, typer.Option("--origin", help="Origin observation date YYYY-MM-DD (UTC).")],
    series: Annotated[str, typer.Option("--series", help="Exact supplied series ID.")],
    horizon: Annotated[str, typer.Option("--horizon", help="Calendar-day horizon, e.g. 30d.")] = "30d",
    observations: Annotated[
        Path | None, typer.Option("--observations", help="Operator-supplied dated quotes CSV.")
    ] = None,
    source: Annotated[
        str | None, typer.Option("--source", help="Exact quote source ID, if ambiguous.")
    ] = None,
    basis: Annotated[str | None, typer.Option("--basis", help="Exact quote basis, if ambiguous.")] = None,
    store: Store = None,
    as_json: JsonFlag = False,
) -> None:
    """Prospectively register a scenario against an available origin quote."""
    from icerx_gold.scenarios.evaluator import register_forecast

    path = scorecard_observations_path(observations)
    if path is None:
        _stop("Provide --observations or ICERX_GOLD_SCORECARD_OBSERVATIONS.")
    assert path is not None
    try:
        origin_date = date.fromisoformat(origin)
        if origin_date.isoformat() != origin:
            raise ValueError("Origin date must be YYYY-MM-DD.")
        registration = register_forecast(
            edition_path(store),
            edition_id,
            origin_date,
            series,
            horizon,
            path,
            source=source,
            basis=basis,
        )
    except sqlite3.IntegrityError:
        _stop("This quote series, source, origin and horizon have already been registered.")
    except (ValidationError, ValueError, OSError, sqlite3.Error):
        _stop(
            "Registration failed: check existing edition, available origin, matching price/horizon and date."
        )
    _emit(registration, as_json, "Prospectively registered operator-assumption scenario.")


@app.command()
def evaluate(
    horizon: Annotated[str, typer.Option("--horizon", help="Calendar-day horizon, e.g. 30d.")] = "30d",
    observations: Annotated[
        Path | None, typer.Option("--observations", help="Operator-supplied dated quotes CSV.")
    ] = None,
    store: Store = None,
    as_json: JsonFlag = False,
) -> None:
    """Score only prospectively registered scenarios against actual supplied target-date quotes."""
    from icerx_gold.scenarios.evaluator import evaluate as score

    try:
        data = score(edition_path(store), horizon, scorecard_observations_path(observations))
    except (ValueError, OSError, sqlite3.Error):
        _stop("Scorecard could not be evaluated: check horizon, archive integrity and observation schema.")
    if as_json:
        _emit(data, True, "")
        return
    table = Table(title="Prospective scenario scorecard (not verified predictive skill)", box=box.ASCII)
    for header in (
        "Quote cohort",
        "Registered",
        "Scored",
        "Pending",
        "Missing",
        "MAPE",
        "P05-P95 hit rate",
        "Direction hit rate",
    ):
        table.add_column(header, no_wrap=False)

    def percent(value: float | None) -> str:
        return "-" if value is None else f"{value:.2f}%"

    for item in data["cohorts"] or [dict(data, series_id="No registered cohort", source="", basis="")]:
        label = " / ".join(str(item[k]) for k in ("series_id", "source", "basis") if item[k])
        table.add_row(
            label,
            str(item["registered_count"]),
            str(item["sample_count"]),
            str(item["pending_count"]),
            str(item["missing_count"]),
            percent(item["mape_pct"]),
            percent(item["interval_coverage_pct"]),
            percent(item["directional_accuracy_pct"]),
        )
    if not data["cohorts"]:
        console.print("No registered cohort; no accuracy statistics.", markup=False)
    console.print(table)
    console.print(" ".join(data["limitations"]), markup=False)


@app.command()
def research(
    question: Annotated[
        str, typer.Argument(help="Optional bounded research question (at most 1000 characters).")
    ] = "",
    input_path: Input = None,
    debate_rounds: Annotated[int, typer.Option("--debate-rounds", min=1, max=3)] = 1,
    language: Annotated[Language, typer.Option("--language", help="Report language (en or zh).")] = "en",
    context: Annotated[
        ContextMode,
        typer.Option("--context", help="Opt-in context; official news also needs operator enablement."),
    ] = "none",
    as_json: JsonFlag = False,
    output_format: Annotated[Literal["json", "markdown"] | None, typer.Option("--format")] = None,
    freeze_edition: Annotated[
        bool, typer.Option("--freeze", help="Freeze the verified scenario locally.")
    ] = False,
    store: Store = None,
) -> None:
    """Run an offline evidence review of a hypothetical scenario."""
    from ._research import markdown_report, offline_research

    if as_json and output_format == "markdown":
        _stop("Use either --json or --format markdown.")
    if store is not None and not freeze_edition:
        _stop("--store applies to research --freeze.")
    scenario = _request(input_path)
    try:
        report = asyncio.run(
            offline_research(scenario, debate_rounds, question, language=language, context=context)
        )
        if freeze_edition:
            candidate = simulate(scenario)
            if report["run_sha256"] != candidate.run_sha256:
                raise ValueError("Research and scenario identities differ.")
            report["edition"] = open_edition_store(store).freeze(candidate).model_dump(mode="json")
    except (ValueError, OSError, sqlite3.Error):
        _stop("Deterministic research did not complete.")
    if output_format == "markdown":
        # Markdown files are emitted as UTF-8 irrespective of the Windows
        # console code page, so redirected reports remain portable.
        typer.echo(markdown_report(report).encode("utf-8"))
    else:
        _emit(report, as_json or output_format == "json", "Deterministic offline scenario review.")


@app.command()
def serve(
    host: Annotated[str, typer.Option("--host", help="Local loopback host.")] = "127.0.0.1",
    port: Annotated[int, typer.Option("--port", min=1, max=65_535)] = 8000,
) -> None:
    """Launch the local GoldMind/FastAPI web service."""
    import uvicorn

    try:
        local = host == "localhost" or ip_address(host).is_loopback
    except ValueError:
        local = False
    if not local:
        _stop("The local CLI serves loopback only. Use a managed deployment for public hosting.")
    uvicorn.run("gold_api:app", host=host, port=port)


@app.command("mcp-serve")
def mcp_serve(store: Store = None) -> None:
    """Start the local FastMCP stdio server. Stdout is reserved for MCP."""
    try:
        from icerx_gold.mcp.server import run
    except ModuleNotFoundError as exc:
        if exc.name == "mcp":
            _stop("Install the GoldMind MCP extra before starting the stdio server (pip install '.[mcp]').")
        raise
    run(store)
