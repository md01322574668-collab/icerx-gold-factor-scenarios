from datetime import UTC, datetime
from hashlib import sha256

import pytest
from fastapi.testclient import TestClient

from gold_api import create_app
from gold_models import Dataset, Source
from gold_provider import DataUnavailable
from gold_workbench.compare import ASSETS, Bounds, ComparisonError, compare_periods, comparison_csv
from gold_workbench.editions import from_dataset, frozen_edition
from gold_workbench.freeze import prepare
from source_fetch import _verify_https_origin

EARLY = Bounds(start="2020-01", end="2020-05")
LATE = Bounds(start="2021-01", end="2021-05")
source = Source(
    mode="live",
    source_url="https://thedocs.worldbank.org/en/doc/test/related/CMO-Historical-Data-Monthly.xlsx",
    downloaded_at=datetime(2026, 12, 21, tzinfo=UTC),
    workbook_sha256="a" * 64,
    latest_observation="2025-12",
)


def fixture():
    data = {}
    for year in [2020, 2021]:
        for month in range(1, 6):
            data[f"{year:04d}-{month:02d}"] = {
                asset: (100 + i * 7 + month**2) for i, asset in enumerate(ASSETS)
            }
    return Dataset(prices=data, source=source)


def test_equal_length_distinct_scope_and_selected_cohort():
    ds = fixture()
    del ds.prices["2020-03"]["platinum"]
    # This quote is outside the first comparison period and cannot create a return for Jan.
    ds.prices["2019-12"] = {a: 77 for a in ASSETS}
    report = compare_periods(from_dataset(ds, "current"), EARLY, LATE)
    assert report.period_a.series[0].change_pct == {}
    assert report.period_a.series[0].level_100 == {a: 100 for a in ASSETS}
    assert report.period_a.common_return_months == ["2020-02", "2020-05"]
    assert all(v.n == 2 and v.pearson_r is None for v in report.period_a.gold_correlations.values())
    assert report.period_a.coverage["platinum"].missing_adjacent_returns == ["2020-03", "2020-04"]
    assert report.period_a.coverage["platinum"].period_return_pct is not None
    assert all(v.n == 4 and v.pearson_r is not None for v in report.period_b.gold_correlations.values())


def test_missing_start_does_not_move_anchor_and_constant_returns_stay_undefined():
    ds = fixture()
    del ds.prices["2020-01"]["silver"]
    for i in range(1, 6):
        ds.prices[f"2021-{i:02d}"]["brent"] = 110.0
    report = compare_periods(from_dataset(ds, "cache-only"), EARLY, LATE)
    assert all("silver" not in row.level_100 for row in report.period_a.series)
    assert report.period_a.coverage["silver"].period_return_pct is None
    assert report.period_b.gold_correlations["brent"].reason == "constant_series"
    assert "workbook_sha256" in comparison_csv(report)


@pytest.mark.parametrize(
    "a,b",
    [
        (EARLY, Bounds(start="2020-05", end="2020-09")),
        (EARLY, Bounds(start="2021-01", end="2021-04")),
        (Bounds(start="0000-01", end="0000-05"), LATE),
        (EARLY, Bounds(start="2021-02", end="2021-06")),
    ],
)
def test_bad_windows(a, b):
    with pytest.raises(ComparisonError):
        compare_periods(from_dataset(fixture(), "current"), a, b)


def fetch_fixture():
    prices = fixture().prices
    prices["2019-01"] = {a: 90 for a in ASSETS}
    prices["2025-12"] = {a: 110 for a in ASSETS}
    return Dataset(prices=prices, source=source)


def test_offline_cold_then_atomic_local_edition_preparation(tmp_path, monkeypatch):
    path = tmp_path / "test-edition.json"
    monkeypatch.setenv("GOLD_EDITION_PATH", str(path))
    calls = []

    def upstream(self):
        calls.append(True)
        return fetch_fixture()

    monkeypatch.setattr("gold_workbench.freeze.WorldBankProvider.fetch", upstream)
    client = TestClient(create_app())
    status = client.get("/api/v2/edition")
    assert status.status_code == 503
    assert "gold-factor-freeze" in status.json()["detail"]
    assert not calls
    prepare(path)
    ds = frozen_edition(path)
    fingerprint = sha256(path.read_bytes()).hexdigest()
    assert ds.edition.artifact_sha256 == fingerprint and len(calls) == 1
    response = client.get(
        "/api/v2/compare",
        params={
            "a_start": "2020-01",
            "a_end": "2020-05",
            "b_start": "2021-01",
            "b_end": "2021-05",
        },
    )
    assert response.status_code == 200 and response.json()["edition"]["mode"] == "frozen"
    assert len(calls) == 1
    result = client.get(
        "/api/v2/compare.csv",
        params={
            "a_start": "2020-01",
            "a_end": "2020-05",
            "b_start": "2021-01",
            "b_end": "2021-05",
        },
    )
    assert result.status_code == 200 and fingerprint in result.text
    assert "attachment" in result.headers["content-disposition"]
    assert client.get("/workbench/").status_code == 200
    assert client.get("/api/v2/compare?a_end=2020-02").status_code == 422

    def down(_self):
        raise DataUnavailable("upstream down")

    monkeypatch.setattr("gold_workbench.freeze.WorldBankProvider.fetch", down)
    with pytest.raises(DataUnavailable):
        prepare(path)
    assert sha256(path.read_bytes()).hexdigest() == fingerprint


def test_refuses_origins_and_plain_http():
    for url in [
        "http://www.worldbank.org/",
        "https://example.org/",
        "https://x@y@www.worldbank.org/",
        "https://www.worldbank.org:8080/",
    ]:
        with pytest.raises(ValueError):
            _verify_https_origin(url, {"www.worldbank.org"})
