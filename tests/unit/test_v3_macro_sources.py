"""New public macro adapters and opt-in context boundaries."""

import asyncio
import json
from datetime import UTC, date, datetime, timedelta

import pytest

from icerx_gold.domain.exceptions import ProviderFetchError
from icerx_gold.domain.models import PolicyEvent, PolicyFeed
from icerx_gold.factors import DEFAULT_FACTORS, FIVE_FACTORS, dashboard, dashboard_async
from icerx_gold.infrastructure.cache import ObservationCache
from icerx_gold.providers import configured_macro_provider
from icerx_gold.providers.geopolitical import GPR_CSV, GPR_SERIES, GeopoliticalRiskProvider, parse_gpr
from icerx_gold.providers.market import (
    COT_API,
    COT_SERIES,
    CftcPositionProvider,
    LocalMarketProvider,
    parse_cot,
)
from icerx_gold.providers.news import (
    _FCDO_ENDPOINT,
    _FCDO_PARAMS,
    FcdoAnnouncementsProvider,
    OfficialNewsProvider,
    illustrative_news,
    parse_fcdo,
)

NOW = datetime(2026, 1, 19, 12, tzinfo=UTC)
START = date(2026, 1, 1)
END = date(2026, 1, 19)
COT = {
    "cftc_contract_market_code": "088691",
    "market_and_exchange_names": "GOLD - COMMODITY EXCHANGE INC.",
    "report_date_as_yyyy_mm_dd": "2026-01-13T00:00:00.000",
    "open_interest_all": "1000",
    "m_money_positions_long_all": "400",
    "m_money_positions_short_all": "150",
}
GPR = b"Date,GPR_AI,GPR_AER\n2026-01-01,40,50\n2026-01-02,60,70\n2026-01-03,,60\n2026-01-04,90,80\n2026-01-05,120,100\n"
ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom">
<entry><updated>2026-01-18T10:00:00+00:00</updated>
<link rel="alternate" href="https://www.gov.uk/government/news/test-fixture"/>
<title>Hypothetical fixture title (not a real record)</title><summary>Never fetched or used</summary>
</entry><entry><updated>2026-01-11T10:00:00+00:00</updated>
<link rel="alternate" href="https://www.gov.uk/government/news/old-fixture"/>
<title>Older fixture</title></entry></feed>"""


def test_core_profile_unchanged_and_new_sources_explicit():
    assert [f.definition.factor_id for f in DEFAULT_FACTORS] == [
        "real_rate",
        "broad_dollar",
        "breakeven_inflation",
    ]
    assert [f.definition.factor_id for f in FIVE_FACTORS][-2:] == ["geopolitics", "positioning"]
    p = configured_macro_provider()
    actual = dashboard(p, START, END, 3, factors=FIVE_FACTORS)
    assert len(actual.readings) == 5
    assert all(x.status == "source_unavailable" and x.value is None for x in actual.readings)
    assert asyncio.run(dashboard_async(p, START, END, 3, factors=FIVE_FACTORS)) == actual


def test_cftc_fixed_query_and_provenance_cache(monkeypatch):
    p = CftcPositionProvider(cache=ObservationCache())
    queries = []

    def get(url, params):
        queries.append((url, params))
        return json.dumps([COT]).encode()

    monkeypatch.setattr(p._http, "get", get)
    result = p.fetch(COT_SERIES, START, END)
    assert queries[0][0] == COT_API
    assert "088691" in queries[0][1]["$where"] and queries[0][1]["$limit"] == "1000"
    assert result.observations[0].value == 25.0
    assert result.mode == "cftc_observed" and "revisions" in result.note
    assert p.fetch(COT_SERIES, START, END) == result and len(queries) == 1
    with pytest.raises(ProviderFetchError):
        p.fetch("GOLD' OR 1=1", START, END)
    assert len(queries) == 1


@pytest.mark.parametrize(
    "edit",
    [
        {"cftc_contract_market_code": "999999"},
        {"market_and_exchange_names": "Wrong contract"},
        {"open_interest_all": "0"},
        {"m_money_positions_long_all": "1001"},
        {"open_interest_all": "3e2"},
        {"report_date_as_yyyy_mm_dd": "2026-01-19T01:00:00"},
        {"report_date_as_yyyy_mm_dd": "2026-01-20T00:00:00.000"},
    ],
)
def test_cftc_invalid_rows_fail_closed(edit):
    with pytest.raises(ProviderFetchError):
        parse_cot(json.dumps([COT | edit]).encode(), START, END, NOW)


def test_cftc_duplicate_and_suppressed_data():
    with pytest.raises(ProviderFetchError):
        parse_cot(json.dumps([COT, COT]).encode(), START, END, NOW)
    m = parse_cot(json.dumps([COT | {"open_interest_all": None}]).encode(), START, END, NOW)
    assert m.observations == () and m.mode == "cftc_observed"


def test_gpr_daily_selects_licensed_series_and_missing_not_filled(monkeypatch):
    p = GeopoliticalRiskProvider(cache=ObservationCache())
    seen = []

    def get(url, params):
        seen.append((url, params))
        return GPR

    monkeypatch.setattr(p._http, "get", get)
    series = p.fetch(GPR_SERIES, START, END)
    assert seen == [(GPR_CSV, {})]
    assert series.mode == "gpr_observed"
    assert "Iacoviello and Jonathan Tong" in series.note
    assert [x.value for x in series.observations] == [40, 60, 90, 120]
    assert p.fetch(GPR_SERIES, START, END) == series and len(seen) == 1
    reading = FIVE_FACTORS[-2].score(series, END, 3)
    assert reading.status == "available" and reading.observed_at == date(2026, 1, 5)
    assert reading.days_since_latest == 14 and reading.reference_count == 3


@pytest.mark.parametrize(
    "raw",
    [
        b"not,csv",
        GPR + b"2026-01-01,99,50\n",
        GPR + b"2026-01-20,2,3\n",
        GPR + b"2026-01-06,NaN,3\n",
        GPR + b"2026-01-06,-20,3\n",
    ],
)
def test_gpr_invalid_rows_fail_closed(raw):
    with pytest.raises(ProviderFetchError):
        parse_gpr(raw, START, END, NOW)


def test_public_macro_routes_without_fred(monkeypatch):
    # Replace source construction with deterministic mocked network adapters,
    # then call the same explicit profile used by the API.
    from icerx_gold.providers import macro

    cot, gpr = CftcPositionProvider(), GeopoliticalRiskProvider()
    monkeypatch.setattr(cot._http, "get", lambda *_: json.dumps([COT]).encode())
    monkeypatch.setattr(gpr._http, "get", lambda *_: GPR)
    monkeypatch.setattr(macro, "_public_sources", lambda *_: (gpr, cot))
    result = dashboard(configured_macro_provider(enable_public=True), START, END, 3, factors=FIVE_FACTORS)
    assert [r.status for r in result.readings] == [
        "source_unavailable",
        "source_unavailable",
        "source_unavailable",
        "available",
        "insufficient_history",
    ]
    assert result.readings[-1].value == 25 and result.readings[-1].assumed_direction is None
    assert result.readings[-1].signed_score is None


def test_local_market_observations_never_claim_live_quote(tmp_path):
    path = tmp_path / "licensed.csv"
    path.write_text("series_id,date,value\nGOLD_SPOT_USD,2026-01-01,2000\n", encoding="utf-8")
    provider = LocalMarketProvider(path)
    series = provider.fetch("GOLD_SPOT_USD", START, END)
    assert series.observations[0].value == 2000
    assert series.mode == "local_unverified" and series.source_url is None
    with pytest.raises(ProviderFetchError):
        provider.fetch("DXY", START, END)
    path.write_text("series_id,date,value\nGOLD_SPOT_USD,2026-01-01,0\n", encoding="utf-8")
    with pytest.raises(ProviderFetchError):
        provider.fetch("GOLD_SPOT_USD", START, END)


def test_fcdo_date_is_update_not_publication_and_fixed_source(monkeypatch):
    p = FcdoAnnouncementsProvider()
    seen = []

    def get(url, params):
        seen.append((url, params))
        return ATOM

    monkeypatch.setattr(p._http, "get", get)
    source, items = p.fetch()
    assert seen == [(_FCDO_ENDPOINT, _FCDO_PARAMS)]
    assert items[0].time_basis == "updated" and items[0].published_at is None
    assert items[0].recorded_at == NOW - timedelta(days=1, hours=2)
    assert p.fetch() == (source, items) and len(seen) == 1


@pytest.mark.parametrize(
    "raw",
    [
        b"<!DOCTYPE feed>" + ATOM,
        ATOM.replace(b"https://www.gov.uk/", b"https://attacker.test/"),
        ATOM.replace(b"2026-01-18T10:00:00+00:00", b"2026-01-20T10:00:00+00:00"),
    ],
)
def test_fcdo_unexpected_news_payload_fails_closed(raw):
    with pytest.raises(ProviderFetchError):
        parse_fcdo(raw, NOW)


def test_news_window_coverage_and_explicit_demo(monkeypatch):
    p = OfficialNewsProvider()
    policy = PolicyFeed(
        source_url="https://example.test/feed",
        acquired_at=NOW,
        content_sha256="a" * 64,
        items=(
            PolicyEvent(
                title="Hypothetical policy fixture",
                source_url="https://example.test/article",
                published_at=NOW - timedelta(hours=3),
            ),
        ),
    )
    monkeypatch.setattr(p._policy, "fetch", lambda **_: policy)
    monkeypatch.setattr(p._fcdo, "fetch", lambda: parse_fcdo(ATOM, NOW))
    feed = p.fetch_recent(now=NOW)
    assert len(feed.items) == len(feed.sources) == 2
    assert [item.time_basis for item in feed.items] == ["published", "updated"]
    assert feed.items[0].published_at is not None and feed.items[1].published_at is None

    def unavailable(*args, **kwargs):
        raise ProviderFetchError("Unavailable")

    monkeypatch.setattr(p._fcdo, "fetch", unavailable)
    partial = p.fetch_recent(now=NOW)
    assert len(partial.sources) == 1 and any("FCDO source unavailable" in s for s in partial.limitations)
    monkeypatch.setattr(p._policy, "fetch", unavailable)
    with pytest.raises(ProviderFetchError):
        p.fetch_recent(now=NOW)
    example = illustrative_news(now=NOW)
    assert example.mode == "illustrative_news" and not example.sources
    assert example.items[0].published_at is None and example.items[0].source_url is None
    with pytest.raises(ValueError):
        p.fetch_recent(now=datetime(2026, 1, 19))
