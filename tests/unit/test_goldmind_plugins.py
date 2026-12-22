"""Real module contracts exercised with deterministically injected HTTP transports."""

import asyncio
import sqlite3
from datetime import date
from functools import partial

import httpx
import pytest

from icerx_gold.domain.exceptions import ProviderFetchError, RateLimitError
from icerx_gold.domain.models import ScenarioRequest
from icerx_gold.factors import DEFAULT_FACTORS, FactorRegistry, register_factor
from icerx_gold.infrastructure import cache, http
from icerx_gold.providers import FredProvider, ProviderRegistry
from icerx_gold.scenarios import ScenarioRequest as CompatibleScenarioRequest

_DAY = date(2024, 1, 2)
_KEY = "a" * 32


def _http_transport(monkeypatch, handle):
    transport = httpx.MockTransport(handle)
    monkeypatch.setattr(http.httpx, "Client", partial(httpx.Client, transport=transport))
    monkeypatch.setattr(http.httpx, "AsyncClient", partial(httpx.AsyncClient, transport=transport))


def _response(value="1.25"):
    return httpx.Response(
        200,
        stream=RawData(
            b'{"count":1,"observations":[{"date":"2024-01-02","value":"' + value.encode() + b'"}]}'
        ),
    )


class RawData(httpx.SyncByteStream, httpx.AsyncByteStream):
    def __init__(self, data: bytes):
        self.data = data

    def __iter__(self):
        yield self.data

    async def __aiter__(self):
        yield self.data


def test_compatible_models_and_explicit_plugin_registry():
    assert CompatibleScenarioRequest is ScenarioRequest
    registry = FactorRegistry(DEFAULT_FACTORS)
    assert registry.select("broad_dollar")[0].definition.series_id == "DTWEXBGS"
    with pytest.raises(ValueError, match="unique"):
        register_factor(registry, DEFAULT_FACTORS[0])
    with pytest.raises(KeyError):
        registry.select("DXY")
    providers = ProviderRegistry()
    provider = FredProvider(_KEY)
    providers.register("observations", provider)
    assert providers.configured() == ("observations",)
    assert providers.select("observations") is provider
    with pytest.raises(KeyError):
        providers.select("auto")


@pytest.mark.parametrize("asynchronous", [False, True])
def test_fixed_host_retries_transient_failure_and_keeps_provenance(monkeypatch, asynchronous):
    seen = []

    def handle(request):
        assert request.url.host == "api.stlouisfed.org"
        assert request.url.params["series_id"] == "DFII10"
        seen.append(request)
        return httpx.Response(503) if len(seen) == 1 else _response()

    _http_transport(monkeypatch, handle)
    p = FredProvider(_KEY)
    if asynchronous:
        result = asyncio.run(p.fetch_async("DFII10", _DAY, _DAY))
    else:
        result = p.fetch("DFII10", _DAY, _DAY)
    assert len(seen) == 2
    assert result.observations[0].value == 1.25
    assert _KEY not in result.model_dump_json()


@pytest.mark.parametrize("status,attempts", [(302, 1), (401, 1), (429, 2)])
def test_no_redirect_or_auth_retry_and_rate_limit_is_typed(monkeypatch, status, attempts):
    seen = []

    def handle(request):
        seen.append(request.url.host)
        return httpx.Response(status, headers={"Location": "https://elsewhere.invalid"})

    _http_transport(monkeypatch, handle)
    error = RateLimitError if status == 429 else ProviderFetchError
    with pytest.raises(error) as exc:
        FredProvider(_KEY).fetch("DFII10", _DAY, _DAY)
    assert seen == ["api.stlouisfed.org"] * attempts
    assert _KEY not in str(exc.value)


def test_cache_exact_window_refresh_expiry_and_disk_integrity(tmp_path, monkeypatch):
    seen = []
    clock = [1000.0]
    monkeypatch.setattr(cache.time, "time", lambda: clock[0])

    def handle(request):
        seen.append(request.url.params["observation_end"])
        return _response(str(len(seen)))

    _http_transport(monkeypatch, handle)
    path = tmp_path / "observations.db"
    provider = FredProvider(_KEY, cache=cache.ObservationCache(path, ttl_seconds=10))

    def cross_process():
        return FredProvider(_KEY, cache=cache.ObservationCache(path, ttl_seconds=10))

    first = provider.fetch("DFII10", _DAY, _DAY)
    assert provider.fetch("DFII10", _DAY, _DAY) == first
    assert cross_process().fetch("DFII10", _DAY, _DAY) == first
    updated = provider.fetch("DFII10", _DAY, _DAY, refresh=True)
    assert updated.observations[0].value == 2
    assert cross_process().fetch("DFII10", _DAY, date(2024, 1, 3)).observations[0].value == 3
    clock[0] += 11
    assert cross_process().fetch("DFII10", _DAY, _DAY).observations[0].value == 4
    with sqlite3.connect(path) as db:
        db.execute("UPDATE observations SET payload=?", (b"tampered",))
    assert cross_process().fetch("DFII10", _DAY, _DAY).observations[0].value == 5
    assert _KEY.encode() not in path.read_bytes()


def test_bounded_body_and_provider_failures_never_reuse_stale(tmp_path, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(cache.time, "time", lambda: clock[0])
    _http_transport(monkeypatch, lambda _: _response())
    stored = cache.ObservationCache(tmp_path / "observations.db", ttl_seconds=1)
    assert FredProvider(_KEY, cache=stored).fetch("DFII10", _DAY, _DAY)
    clock[0] += 2
    _http_transport(monkeypatch, lambda _: httpx.Response(200, stream=RawData(b"1234")))
    provider = FredProvider(_KEY, cache=stored)
    provider._http = http.BoundedHttp(max_bytes=3)
    with pytest.raises(ProviderFetchError, match="size limit"):
        provider.fetch("DFII10", _DAY, _DAY)


def test_configured_fred_route_uses_exact_window_cache(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from gold_api import create_app

    seen = []

    def handle(request):
        seen.append(request.url.params["series_id"])
        return _response()

    _http_transport(monkeypatch, handle)
    monkeypatch.setenv("ICERX_GOLD_FRED_API_KEY", _KEY)
    disk = tmp_path / "route-cache.sqlite"
    monkeypatch.setenv("ICERX_GOLD_FRED_CACHE", str(disk))
    with TestClient(create_app(edition_path=tmp_path / "editions.sqlite")) as client:
        params = {"source": "fred", "start": str(_DAY), "end": str(_DAY), "window": 3}
        first = client.get("/api/v2/factors/dashboard", params=params)
        second = client.get("/api/v2/factors/dashboard", params=params)
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert seen == ["DFII10", "DTWEXBGS", "T10YIE"]
    assert disk.is_file()
    assert _KEY not in first.text and _KEY.encode() not in disk.read_bytes()


_POLICY = (
    b'<rss version="2.0"><channel><item><title>Example official bulletin</title>'
    b"<link>https://www.federalreserve.gov/newsevents/pressreleases/monetary20240102a.htm</link>"
    b"<pubDate>Tue, 2 Jan 2024 19:00:00 GMT</pubDate></item></channel></rss>"
)


@pytest.mark.parametrize(
    "raw",
    [
        _POLICY.replace(b"www.federalreserve.gov", b"not.federalreserve.gov"),
        _POLICY.replace(b"19:00:00 GMT", b"19:00:00"),
        b'<!DOCTYPE rss [<!ENTITY example "unsafe">]>' + _POLICY,
        b"<html/>",
    ],
)
def test_policy_feed_rejects_bad_provenance(raw):
    from datetime import UTC, datetime

    from icerx_gold.providers.policy import parse_feed

    with pytest.raises(ProviderFetchError, match="Federal Reserve"):
        parse_feed(raw, datetime(2024, 1, 3, tzinfo=UTC))


def test_policy_endpoint_requires_opt_in_and_returns_hashed_metadata(monkeypatch, tmp_path):
    from hashlib import sha256

    from fastapi.testclient import TestClient

    from gold_api import create_app
    from icerx_gold.providers.policy import SOURCE_URL

    seen = []

    def handle(request):
        seen.append(str(request.url))
        return httpx.Response(200, stream=RawData(_POLICY))

    _http_transport(monkeypatch, handle)
    monkeypatch.delenv("ICERX_GOLD_ENABLE_FED_POLICY", raising=False)
    with TestClient(create_app(edition_path=tmp_path / "edition.sqlite")) as client:
        endpoint = "/api/v2/context/policy-releases?limit=1"
        assert client.get(endpoint).status_code == 503
        assert seen == []
        monkeypatch.setenv("ICERX_GOLD_ENABLE_FED_POLICY", "1")
        response = client.get(endpoint)
        repeated = client.get(endpoint)
    assert response.status_code == repeated.status_code == 200
    result = response.json()
    assert result == repeated.json()
    assert result["source_url"] == SOURCE_URL
    assert result["content_sha256"] == sha256(_POLICY).hexdigest()
    assert result["items"][0]["published_at"] == "2024-01-02T19:00:00Z"
    assert seen == [SOURCE_URL]
