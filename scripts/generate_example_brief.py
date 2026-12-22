#!/usr/bin/env python3
"""Generate one labelled offline scenario artifact without data, models or publication."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

HYPOTHETICAL_INPUT = {
    "base_price": 100,
    "base_mode": "hypothetical",
    "horizon_months": 3,
    "annual_drift_pct": 1,
    "annual_volatility_pct": 15,
    "paths": 1000,
    "seed": 7,
    "factors": [],
}


def _run_cli(args: list[str], destination: Path) -> None:
    # Keep only platform/runtime env necessary for the deterministic CLI.
    # Never forward provider or LLM credentials to the subprocess.
    pass_env = {
        key: value
        for key, value in os.environ.items()
        if key.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "HOME", "USERPROFILE"}
    }
    pass_env.update(
        {
            "PYTHONUTF8": "1",
            "LANGCHAIN_TRACING_V2": "false",
            "LANGSMITH_TRACING": "false",
        }
    )
    with destination.open("wb") as output:
        subprocess.run(
            [sys.executable, "-m", "icerx_gold.cli", *args],
            stdout=output,
            env=pass_env,
            check=True,
            timeout=120,
        )


def generate(output: Path) -> None:
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    scenario_path = output / "scenario-input.json"
    scenario_path.write_text(json.dumps(HYPOTHETICAL_INPUT, indent=2) + "\n", encoding="utf-8")

    result_path = output / "scenario.json"
    _run_cli(["simulate", "--input", str(scenario_path), "--json"], result_path)
    result = json.loads(result_path.read_text(encoding="utf-8"))

    report_path = output / "research.md"
    _run_cli(
        [
            "research",
            "Review these hypothetical assumptions and uncertainty.",
            "--input",
            str(scenario_path),
            "--language",
            "en",
            "--context",
            "none",
            "--freeze",
            "--store",
            str(output / "editions.sqlite3"),
            "--format",
            "markdown",
        ],
        report_path,
    )
    report = report_path.read_text(encoding="utf-8")
    if result["run_sha256"] not in report or not (output / "editions.sqlite3").is_file():
        raise ValueError("Example report and frozen scenario could not be reconciled.")
    report_path.write_text(
        "# Weekday GoldMind scenario example\n\n"
        "**Data status:** No observed market data; the generated date is an execution timestamp, not a market date.\n\n"
        "**Scope:** offline, fixed simulation assumptions; no live gold quote, market-calendar inference, "
        "news feed, or external model. No trading recommendation.\n\n" + report,
        encoding="utf-8",
    )
    # A deterministic example is ineligible for prospective scoring. Produce
    # a truthful empty status beside it, without market inputs or a registration.
    scorecard_path = output / "scorecard.json"
    _run_cli(
        ["evaluate", "--horizon", "30d", "--store", str(output / "editions.sqlite3"), "--json"],
        scorecard_path,
    )
    scorecard = json.loads(scorecard_path.read_text(encoding="utf-8"))
    if (
        scorecard["status"] != "no_scored_observations"
        or scorecard["sample_count"] != 0
        or scorecard["registered_count"] != 0
        or any(
            scorecard[key] is not None
            for key in ("mape_pct", "interval_coverage_pct", "directional_accuracy_pct")
        )
    ):
        raise ValueError("Illustrative scenarios are not eligible for prospective scorecard metrics.")
    manifest = {
        "kind": "hypothetical_scenario_example",
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "source_observation_date": None,
        "observed_market_data": False,
        "trading_calendar_checked": False,
        "model": "deterministic",
        "run_sha256": result["run_sha256"],
        "source_commit": os.environ.get("GITHUB_SHA"),
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    generate(arguments.output)


if __name__ == "__main__":
    main()
