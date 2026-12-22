import hashlib
import io
import json
import math
import sqlite3
from datetime import date
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import ValidationError

from icerx_gold.factors import dashboard
from icerx_gold.providers import DataFetchError, FredProvider, LocalCsvProvider
from icerx_gold.scenarios import ScenarioRequest, simulate
from icerx_gold.scenarios.editions import EditionStore
from icerx_gold.scenarios.engine import canonical_bytes


def test_simulation_reproducible_typed_checksum_and_sorted_quantiles():
    a = simulate({})
    b = simulate(ScenarioRequest())
    assert a == b
    h = hashlib.sha256(canonical_bytes(a.model_dump(mode="json", exclude={"run_sha256"}))).hexdigest()
    assert a.run_sha256 == h
    assert a.fan[0].p05 == a.fan[0].p95 == 100
    assert len(a.fan) == 13
    assert all(p.p05 <= p.p25 <= p.p50 <= p.p75 <= p.p95 for p in a.fan)
    assert simulate({"seed": 43}).run_sha256 != h


def test_formula_and_zero_volatility():
    r = simulate(
        {
            "annual_volatility_pct": 0,
            "annual_drift_pct": 10,
            "factors": [{"name": "real_rate", "shock_pct": 2, "elasticity": -1.5}],
        }
    )
    assert r.effective_annual_drift_pct == 7
    assert r.fan[12].p05 == r.fan[12].p95 == pytest.approx(100 * math.exp(0.07))
    assert r.mode == "hypothetical_simulation"


@pytest.mark.parametrize(
    "bad",
    [
        {"paths": 99},
        {"paths": 3001},
        {"seed": -1},
        {"seed": True},
        {"seed": "42"},
        {"annual_volatility_pct": float("nan")},
        {"base_price": 0},
        {"horizon_months": 61},
        {"base_mode": "live"},
        {"source": "fabricated"},
        {"factors": [{"name": "bad id", "shock_pct": 2, "elasticity": 1}]},
        {"factors": [{"name": "same", "shock_pct": 2, "elasticity": 1}] * 2},
        {"factors": [{"name": "toomuch", "shock_pct": 100, "elasticity": 5}]},
    ],
)
def test_rejected_assumptions(bad):
    with pytest.raises(ValidationError):
        simulate(bad)


def test_edition_no_implicit_create_and_verifies_tampering(tmp_path):
    path = tmp_path / "test.db"
    store = EditionStore(path)
    assert store.list() == [] and not path.exists()
    a = simulate({})
    first = store.freeze(a)
    assert first == store.freeze(a.model_dump())
    second = store.freeze(simulate({"annual_drift_pct": 8}))
    assert len(store.list()) == 2
    assert store.get(first.edition_id).result == a
    d = store.compare(first.edition_id, second.edition_id)
    assert d.same_basis and d.drift_delta_pct == 5 and d.terminal_p50_delta > 0
    assert d.input_changes["annual_drift_pct"].old == 3
    different = store.freeze(simulate({"horizon_months": 6}))
    assert store.compare(first.edition_id, different.edition_id).terminal_p50_delta is None
    with pytest.raises(ValueError):
        store.freeze(a.model_copy(update={"effective_annual_drift_pct": 99}))
    with sqlite3.connect(path) as db:
        db.execute("UPDATE scenario_editions SET payload=? WHERE edition_id=?", (b"{}", first.edition_id))
    with pytest.raises(ValueError, match="integrity"):
        store.get(first.edition_id)
    with pytest.raises(KeyError):
        store.compare("ed-" + "f" * 64, second.edition_id)


def test_local_observed_factor_lookback_without_future_or_imputation(tmp_path):
    p = tmp_path / "operator.csv"
    p.write_text(
        "series_id,date,value\n"
        + "".join(
            f"DFII10,2024-01-{i:02d},{value}\n" for i, value in enumerate([1, 2, 3, 4, 5, ".", 6, 99], 1)
        )
        + "".join(f"DTWEXBGS,2024-01-{i:02d},10\n" for i in range(1, 8)),
        encoding="utf-8",
    )
    r = dashboard(LocalCsvProvider(p), date(2024, 1, 1), date(2024, 1, 7), window=5)
    first, second, third = r.readings
    assert first.mode == "local_unverified" and first.source_url is None
    assert first.source_sha256 == hashlib.sha256(p.read_bytes()).hexdigest()
    assert first.value == 6 and first.reference_count == 5 and first.reference_mean == 3
    assert first.z_score == pytest.approx(3 / math.sqrt(2)) and first.signed_score < 0
    assert second.status == "constant_reference" and second.z_score is None
    assert third.status == "insufficient_history" and third.value is None
    broken = dashboard(LocalCsvProvider(tmp_path / "not-found"), date(2024, 1, 1), date(2024, 1, 7), window=5)
    assert all(row.status == "source_unavailable" for row in broken.readings)


def test_fred_uses_fixed_endpoint_and_never_echoes_credential():
    key = "a" * 32
    start, end = date(2024, 1, 1), date(2024, 1, 7)
    body = json.dumps(
        {
            "count": 2,
            "observations": [{"date": "2024-01-02", "value": "1.8"}, {"date": "2024-01-06", "value": "."}],
        }
    ).encode()

    def read(req, timeout):
        dest = urlsplit(req.full_url)
        assert (dest.scheme, dest.hostname, dest.path) == (
            "https",
            "api.stlouisfed.org",
            "/fred/series/observations",
        )
        params = parse_qs(dest.query)
        assert params["observation_start"] == ["2024-01-01"] and params["api_key"] == [key]
        assert timeout == 6
        return io.BytesIO(body)

    series = FredProvider(key, opener=read).fetch("DFII10", start, end)
    assert series.mode == "fred_observed" and series.source_url.endswith("/DFII10")
    assert len(series.observations) == 1 and series.content_sha256 == hashlib.sha256(body).hexdigest()
    assert key not in series.model_dump_json()

    def failure(req, timeout):
        raise OSError(req.full_url)

    with pytest.raises(DataFetchError) as info:
        FredProvider(key, opener=failure).fetch("DFII10", start, end)
    assert key not in str(info.value)
    with pytest.raises(DataFetchError):
        FredProvider(key, opener=read).fetch("UNSUPPORTED", start, end)
