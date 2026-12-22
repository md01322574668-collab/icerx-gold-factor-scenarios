"""Prospective, cohort-specific scorecards never backfill hypothetical performance."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from icerx_gold.cli import app
from icerx_gold.scenarios import ScenarioRequest, editions, evaluator, simulate
from icerx_gold.scenarios.editions import EditionStore

ORIGIN = date(2025, 3, 3)
TARGET = date(2025, 4, 2)
HEADER = "date,available_at,series_id,source,currency,unit,basis,price\n"
BASE = "2025-03-03,2025-03-03T17:00:00Z,GOLD,SUPPLIED,USD,troy_ounce,spot_close,100\n"
REAL = "2025-04-02,2025-04-02T17:00:00Z,GOLD,SUPPLIED,USD,troy_ounce,spot_close,110\n"


class Clock(datetime):
    current = datetime(2025, 3, 3, 20, tzinfo=UTC)

    @classmethod
    def now(cls, tz=None):
        return cls.current.astimezone(tz) if tz else cls.current.replace(tzinfo=None)


@pytest.fixture(autouse=True)
def test_clock(monkeypatch):
    Clock.current = datetime(2025, 3, 3, 20, tzinfo=UTC)
    monkeypatch.setattr(evaluator, "datetime", Clock)
    monkeypatch.setattr(editions, "datetime", Clock)
    monkeypatch.delenv("ICERX_GOLD_SCORECARD_OBSERVATIONS", raising=False)
    monkeypatch.delenv("ICERX_GOLD_EDITION_DB", raising=False)
    monkeypatch.delenv("ICERX_GOLD_EDITION_STORE", raising=False)


def csv_file(tmp_path: Path, rows: str = BASE) -> Path:
    path = tmp_path / "quotes.csv"
    path.write_text(HEADER + rows, encoding="utf-8")
    return path


def frozen(store: Path, *, base=100, month=1, mode="operator_assumption"):
    return EditionStore(store).freeze(
        simulate(
            ScenarioRequest(
                base_price=base,
                base_mode=mode,
                horizon_months=month,
                annual_drift_pct=12.0,
                annual_volatility_pct=0.0,
                paths=100,
            )
        )
    )


def register(db, quote_file, edition_id=None, **kwargs):
    return evaluator.register_forecast(
        db,
        edition_id or frozen(db).edition_id,
        ORIGIN,
        "GOLD",
        "30d",
        quote_file,
        **kwargs,
    )


def assert_null(data):
    assert data["status"] == "no_scored_observations"
    assert data["sample_count"] == 0
    assert all(data[k] is None for k in ("mape_pct", "interval_coverage_pct", "directional_accuracy_pct"))


def test_empty_archive_and_hypothetical_editions_are_not_scores(tmp_path):
    db = tmp_path / "missing.sqlite"
    result = evaluator.evaluate(db)
    assert_null(result)
    assert result["registered_count"] == 0
    assert not db.exists()
    frozen(db, mode="hypothetical")
    before = db.read_bytes()
    assert_null(evaluator.evaluate(db))
    assert db.read_bytes() == before


def test_registered_pending_exact_target_and_realized_metrics(tmp_path):
    db = tmp_path / "db.sqlite"
    path = csv_file(tmp_path)
    registration = register(db, path)
    assert registration["target_date"] == TARGET.isoformat()
    empty = evaluator.evaluate(db, observations=path)
    assert_null(empty)
    assert empty["pending_count"] == 1
    assert empty["registered_count"] == 1
    assert len(empty["observations_sha256"]) == 64
    # A non-target quote and identical target quote from another source cannot be matched.
    Clock.current = datetime(2025, 4, 3, 20, tzinfo=UTC)
    path = csv_file(tmp_path, BASE + REAL.replace("SUPPLIED", "OTHER") + REAL.replace("04-02", "04-01"))
    wrong = evaluator.evaluate(db, observations=path)
    assert_null(wrong)
    assert wrong["missing_count"] == 1
    path = csv_file(tmp_path, BASE + REAL)
    before = db.read_bytes()
    report = evaluator.evaluate(db, observations=path)
    assert report["sample_count"] == report["registered_count"] == 1
    assert report["status"] == "available"
    assert report["mape_pct"] == pytest.approx(abs(110 - registration["p50"]) / 110 * 100)
    assert report["interval_coverage_pct"] == 0
    assert report["directional_accuracy_pct"] == 100
    [cohort] = report["cohorts"]
    [sample] = cohort["samples"]
    assert sample["registration_sha256"] == registration["registration_sha256"]
    assert sample["realized_price"] == 110
    assert sample["origin_csv_sha256"] == registration["origin_csv_sha256"]
    assert db.read_bytes() == before


def test_multiple_cohorts_not_pooled_and_exact_interval_hit(tmp_path):
    db = tmp_path / "db.sqlite"
    path = csv_file(tmp_path, BASE + BASE.replace("SUPPLIED", "OTHER"))
    with pytest.raises(ValueError):
        register(db, path)
    one = register(db, path, source="SUPPLIED")
    two = register(db, path, source="OTHER")
    Clock.current = datetime(2025, 4, 3, 20, tzinfo=UTC)
    real_one = REAL.replace(",110", f",{one['p50']}")
    real_two = REAL.replace("SUPPLIED", "OTHER").replace(",110", f",{two['p50']}")
    data = evaluator.evaluate(db, observations=csv_file(tmp_path, BASE + real_one + real_two))
    assert data["sample_count"] == 2 and data["mape_pct"] is None
    assert all(c["interval_coverage_pct"] == 100 for c in data["cohorts"])
    assert all(c["mape_pct"] == 0 for c in data["cohorts"])


def test_duplicate_and_nonmatching_edition_rejected(tmp_path):
    db = tmp_path / "db.sqlite"
    path = csv_file(tmp_path)
    for kwargs in ({"base": 99}, {"month": 2}, {"mode": "hypothetical"}):
        with pytest.raises(ValueError):
            register(db, path, frozen(db, **kwargs).edition_id)
    with pytest.raises(ValueError):
        register(db, path, "ed-" + "f" * 64)
    first = register(db, path)
    with pytest.raises(sqlite3.IntegrityError):
        register(db, path)
    assert first["registered_at"].startswith("2025-03-03T20:00:00")
    Clock.current = datetime(2025, 4, 3, 20, tzinfo=UTC)
    # Even if stored edition and CSV are valid, a past origin cannot be registered today.
    with pytest.raises(ValueError):
        register(db, path)


@pytest.mark.parametrize(
    "rows",
    [
        BASE + BASE,
        BASE + REAL,
        BASE.replace(",100", ",0"),
        BASE.replace(",100", ",nan"),
        BASE.replace(",100", ",-1"),
        BASE.replace(",100", ",1e1000"),
        BASE.replace("17:00:00Z", "17:00:00"),
        BASE.replace("2025-03-03T", "2025-03-02T"),
        BASE.replace("troy_ounce", "gram"),
        BASE.replace("spot_close", "future"),
        BASE.replace("SUPPLIED", "file:///private/path"),
        BASE.strip() + ",extra\n",
        BASE.rsplit(",", 1)[0] + "\n",
    ],
)
def test_rejects_bad_quotes(tmp_path, rows):
    with pytest.raises(ValueError):
        evaluator.read_quotes(csv_file(tmp_path, rows), now=Clock.current)


@pytest.mark.parametrize("value", ["0d", "31d", "1801d", "030d", "30", "30D", "1m", "foo"])
def test_bad_horizon(value):
    with pytest.raises(ValueError):
        evaluator.horizon_days(value)


def test_reject_tampered_registration_and_missing_edition(tmp_path):
    db = tmp_path / "db.sqlite"
    path = csv_file(tmp_path)
    register(db, path)
    with sqlite3.connect(db) as cx:
        cx.execute("UPDATE forecast_registrations SET payload=?", (b"{}",))
    with pytest.raises(ValueError):
        evaluator.evaluate(db)


def test_cli_json_and_rich_scorecard_are_read_only_without_quotes(tmp_path):
    db = tmp_path / "not-created.sqlite"
    runner = CliRunner()
    result = runner.invoke(app, ["evaluate", "--store", str(db), "--horizon", "30d", "--json"])
    assert result.exit_code == 0, result.output
    assert_null(json.loads(result.output))
    table = runner.invoke(app, ["evaluate", "--store", str(db)])
    assert table.exit_code == 0 and "No registered cohort" in table.output
    assert not db.exists()
    path = csv_file(tmp_path)
    eid = frozen(db).edition_id
    result = runner.invoke(
        app,
        [
            "register-forecast",
            eid,
            "--store",
            str(db),
            "--origin",
            ORIGIN.isoformat(),
            "--series",
            "GOLD",
            "--observations",
            str(path),
            "--json",
        ],
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["edition_id"] == eid
    result = runner.invoke(app, ["evaluate", "--store", str(db), "--observations", str(path), "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["pending_count"] == 1


def test_scorecard_and_readonly_editions_do_not_initialize_unrelated_sqlite(tmp_path):
    from icerx_gold.cli._local import open_edition_store

    db = tmp_path / "unrelated.sqlite"
    with sqlite3.connect(db) as cx:
        cx.execute("CREATE TABLE unrelated (anything TEXT)")
    before = db.read_bytes()
    assert_null(evaluator.evaluate(db))
    archive = open_edition_store(db, read_only=True)
    assert archive.list() == []
    assert archive.get("ed-" + "a" * 64) is None
    assert db.read_bytes() == before
