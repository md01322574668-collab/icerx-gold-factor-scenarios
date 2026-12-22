"""Canonical routes, injectable repositories and the original app interface."""

from __future__ import annotations

import asyncio
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from icerx_gold.agents.checkpoints import CheckpointStore
from icerx_gold.api import create_app
from icerx_gold.api.deps import get_edition_store
from icerx_gold.infrastructure.storage import SQLiteRepository
from icerx_gold.scenarios import ScenarioRequest, simulate
from icerx_gold.scenarios.editions import EditionStore


def test_canonical_app_grouped_openapi_and_legacy_routes(tmp_path, monkeypatch):
    monkeypatch.delenv("ICERX_GOLD_FACTORS_CSV", raising=False)
    monkeypatch.delenv("ICERX_GOLD_FRED_API_KEY", raising=False)
    monkeypatch.delenv("ICERX_GOLD_ENABLE_PUBLIC_MACRO", raising=False)
    with TestClient(create_app(edition_path=tmp_path / "edition.sqlite")) as client:
        paths = client.get("/openapi.json").json()["paths"]
        for path, tag in (
            ("/api/v2/scenarios/simulate", "GoldMind scenarios"),
            ("/api/v2/editions", "GoldMind editions"),
            ("/api/v2/factors/history", "GoldMind factors and context"),
            ("/api/v2/research/run", "GoldMind research"),
        ):
            operation = next(iter(paths[path].values()))
            assert operation["tags"] == [tag]
        assert "/api/v1/report" in paths and "/api/v2/compare" in paths
        assert client.get("/health").status_code == 200
        ready = client.get("/ready").json()
        assert ready["status"] == "ready" and ready["provider_configuration"] == {"csv": False, "fred": False}
        params = {"start": "2020-01-01", "end": "2020-01-05"}
        assert client.get("/api/v2/factors/latest", params=params).status_code == 503
        assert (
            client.get("/api/v2/factors/latest", params={**params, "source": "public_macro"}).status_code
            == 503
        )


def test_factor_history_local_provider_and_profile_allowlist(tmp_path, monkeypatch):
    path = tmp_path / "factors.csv"
    path.write_text("series_id,date,value\nDFII10,2020-01-01,1.0\nDFII10,2020-01-02,2.0\n", encoding="utf-8")
    monkeypatch.setenv("ICERX_GOLD_FACTORS_CSV", str(path))
    # A malformed, unselected credential must not affect the local provider.
    monkeypatch.setenv("ICERX_GOLD_FRED_API_KEY", "not-a-valid-key")
    with TestClient(create_app(edition_path=tmp_path / "edition.sqlite")) as client:
        params = {"series_id": "DFII10", "start": "2020-01-01", "end": "2020-01-02", "source": "csv"}
        result = client.get("/api/v2/factors/history", params=params)
        assert result.status_code == 200, result.text
        value = result.json()
        assert value["mode"] == "local_unverified" and value["series_id"] == "DFII10"
        assert len(value["observations"]) == 2
        assert (
            client.get("/api/v2/factors/history", params={**params, "series_id": "UNLISTED"}).status_code
            == 422
        )


def test_canonical_direct_and_stream_contract(tmp_path, monkeypatch):
    monkeypatch.delenv("ICERX_GOLD_LLM_API_KEY", raising=False)
    monkeypatch.delenv("ICERX_GOLD_LLM_MODEL", raising=False)
    app = create_app(edition_path=tmp_path / "edition.sqlite")
    with TestClient(app) as client:
        body = {"scenario": {"paths": 100, "horizon_months": 3}, "language": "zh"}
        direct = client.post("/api/v2/research/run", json=body)
        assert direct.status_code == 200, direct.text
        stream = client.post("/api/v2/research/stream", json=body)
        assert stream.status_code == 200
        last = stream.text.strip().split("\n\n")[-1]
        assert last.startswith("event: result\n")
        assert direct.json() == json.loads(last.splitlines()[1][6:])
        assert direct.json()["language"] == "zh"
        assert (
            client.post("/api/v2/research/run", json={**body, "retain_checkpoint": True}).status_code == 422
        )
        assert client.post("/api/v2/research/run", json={**body, "mode": "llm"}).status_code == 503


def test_shared_sqlite_repository_edition_and_checkpoint(tmp_path):
    path = tmp_path / "nested" / "shared.sqlite"
    db = SQLiteRepository(path)
    editions = EditionStore(path, repository=db)
    checkpoints = CheckpointStore(repository=db)
    edition = editions.freeze(simulate(ScenarioRequest(horizon_months=3, paths=100)))
    token, journal = checkpoints.open()
    journal.append("event: stage\ndata: {}\n\n")
    journal.terminate()
    reopened = SQLiteRepository(path)
    restored = CheckpointStore(repository=reopened).find(token)
    assert restored is not None and restored.done

    async def replay():
        return [frame async for frame in restored.read(0)]

    assert asyncio.run(replay()) == ["id: 1\nevent: stage\ndata: {}\n\n"]
    assert EditionStore(path, repository=reopened).get(edition.edition_id).meta == edition
    with sqlite3.connect(path) as conn:
        names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"scenario_editions", "research_checkpoint"} <= names
    assert token.encode() not in path.read_bytes()


def test_edition_dependency_override_and_freeze_alias(tmp_path):
    app = create_app(edition_path=tmp_path / "unused.sqlite")
    injected_path = tmp_path / "injected.sqlite"
    app.dependency_overrides[get_edition_store] = lambda: EditionStore(injected_path)
    scenario = {"scenario": {"paths": 100, "horizon_months": 3}}
    with TestClient(app) as client:
        original = client.post("/api/v2/editions", json=scenario)
        alias = client.post("/api/v2/editions/freeze", json=scenario)
        assert original.status_code == alias.status_code == 200
        assert original.json() == alias.json()
    assert injected_path.is_file()
    assert not (tmp_path / "unused.sqlite").exists()


def test_canonical_stream_replay_does_not_resimulate(tmp_path, monkeypatch):
    app = create_app(edition_path=tmp_path / "edition.sqlite")
    endpoint = "/api/v2/research/stream"
    with TestClient(app) as client:
        response = client.post(endpoint, json={"scenario": {"paths": 100}, "retain_checkpoint": True})
        assert response.status_code == 200
        token = response.headers["x-goldmind-checkpoint"]

        def fail(*_):
            pytest.fail("Replay must not run a simulation")

        monkeypatch.setattr("icerx_gold.api.routers.research.simulate", fail)
        replay = client.get(endpoint, headers={"x-goldmind-checkpoint": token, "last-event-id": "3"})
        assert replay.text == "\n\n".join(response.text.split("\n\n")[3:])


def test_five_factor_local_profile_and_market_history(tmp_path, monkeypatch):
    from icerx_gold.factors import FIVE_FACTORS

    factor_file = tmp_path / "factor-observations.csv"
    rows = ["series_id,date,value"]
    for factor in FIVE_FACTORS:
        for i in range(1, 6):
            rows.append(f"{factor.definition.series_id},2020-01-0{i},{i}")
    factor_file.write_text("\n".join(rows) + "\n", encoding="utf-8")
    monkeypatch.setenv("ICERX_GOLD_FACTORS_CSV", str(factor_file))
    monkeypatch.delenv("ICERX_GOLD_MARKET_CSV", raising=False)
    params = {"start": "2020-01-01", "end": "2020-01-05", "window": 3, "source": "csv"}
    with TestClient(create_app(edition_path=tmp_path / "editions.sqlite")) as client:
        old = client.get("/api/v2/factors/latest", params=params)
        five = client.get("/api/v2/factors/latest", params={**params, "profile": "five"})
        assert old.status_code == five.status_code == 200
        assert len(old.json()["readings"]) == 3
        assert len(five.json()["readings"]) == 5
        assert {item["factor_id"] for item in five.json()["readings"]} == {
            factor.definition.factor_id for factor in FIVE_FACTORS
        }
        query = {"start": "2020-01-01", "end": "2020-01-05", "series_id": "GOLD_SPOT_USD"}
        assert client.get("/api/v2/context/market-history", params=query).status_code == 503
        market_file = tmp_path / "licensed-input.csv"
        market_file.write_text("series_id,date,value\nGOLD_SPOT_USD,2020-01-02,1400.5\n", encoding="utf-8")
        monkeypatch.setenv("ICERX_GOLD_MARKET_CSV", str(market_file))
        market = client.get("/api/v2/context/market-history", params=query)
        assert market.status_code == 200, market.text
        assert market.json()["mode"] == "local_unverified"
        assert market.json()["observations"] == [{"date": "2020-01-02", "value": 1400.5}]


def test_corrupt_durable_checkpoint_fails_without_exposing_payload(tmp_path, monkeypatch):
    monkeypatch.setenv("ICERX_GOLD_CHECKPOINT_DB", str(tmp_path / "journal.sqlite"))
    app = create_app(edition_path=tmp_path / "editions.sqlite")
    with TestClient(app) as client:
        response = client.post(
            "/api/v2/research/stream", json={"scenario": {"paths": 100}, "retain_checkpoint": True}
        )
        assert response.status_code == 200
        token = response.headers["x-goldmind-checkpoint"]
    with sqlite3.connect(tmp_path / "journal.sqlite") as conn:
        conn.execute("UPDATE research_checkpoint SET frames = 'private-invalid-json'")
    with TestClient(create_app(edition_path=tmp_path / "editions.sqlite")) as client:
        replay = client.get("/api/v2/research/stream", headers={"x-goldmind-checkpoint": token})
    assert replay.status_code == 503
    assert "private-invalid-json" not in replay.text
