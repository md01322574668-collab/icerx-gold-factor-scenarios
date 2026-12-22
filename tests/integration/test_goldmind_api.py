"""Offline integration contract for the public scenario and research routes."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from gold_api import create_app


def sample():
    return {
        "base_price": 100.0,
        "base_mode": "hypothetical",
        "horizon_months": 3,
        "annual_drift_pct": 2.0,
        "annual_volatility_pct": 15.0,
        "paths": 100,
        "seed": 7,
        "factors": [{"name": "illustrative_rate_shock", "shock_pct": 1.0, "elasticity": -0.5}],
    }


@pytest.fixture
def client(tmp_path: Path, monkeypatch):
    for name in (
        "ICERX_GOLD_LLM_MODEL",
        "ICERX_GOLD_LLM_API_KEY",
        "ICERX_GOLD_FACTORS_CSV",
        "ICERX_GOLD_FRED_API_KEY",
    ):
        monkeypatch.delenv(name, raising=False)
    with TestClient(create_app(edition_path=tmp_path / "test.sqlite3")) as http:
        yield http


def test_scenario_roundtrip_and_bounds(client):
    payload = sample()
    first = client.post("/api/v2/scenarios/simulate", json=payload)
    assert first.status_code == 200, first.text
    output = first.json()
    assert output["mode"] == "hypothetical_simulation"
    assert output == client.post("/api/v2/scenarios/simulate", json=payload).json()
    assert len(output["run_sha256"]) == 64
    assert output["fan"][0]["p50"] == 100.0
    for point in output["fan"]:
        vals = [point[k] for k in ("p05", "p25", "p50", "p75", "p95")]
        assert vals == sorted(vals)
    assert client.post("/api/v2/scenarios/simulate", json={**payload, "paths": 999999}).status_code == 422
    assert client.post("/api/v2/scenarios/simulate", json={**payload, "base_price": -1}).status_code == 422
    assert client.post("/api/v2/scenarios/simulate", json={**payload, "surprise": "bad"}).status_code == 422


def test_immutable_editions_and_diff(client):
    assert client.get("/api/v2/editions").json() == []
    one = client.post("/api/v2/editions", json={"scenario": sample()})
    assert one.status_code == 200, one.text
    a = one.json()["edition_id"]
    again = client.post("/api/v2/editions", json={"scenario": sample()}).json()
    assert again["edition_id"] == a
    b = client.post("/api/v2/editions", json={"scenario": {**sample(), "annual_drift_pct": 3.0}}).json()[
        "edition_id"
    ]
    assert len(client.get("/api/v2/editions").json()) == 2
    diff = client.get("/api/v2/editions/compare", params={"a": a, "b": b})
    assert diff.status_code == 200, diff.text
    assert diff.json()["same_basis"] is True
    assert diff.json()["drift_delta_pct"] == pytest.approx(1)
    fetched = client.get("/api/v2/editions/" + a)
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["meta"]["edition_id"] == a
    assert client.get("/api/v2/editions/ed-" + "0" * 64).status_code == 404


def test_deterministic_sse_and_opt_in_llm(client):
    body = {"scenario": sample(), "mode": "offline", "debate_rounds": 2}
    response = client.post("/api/v2/agent/research/stream", json=body)
    assert response.status_code == 200
    events = []
    for block in response.text.strip().split("\n\n"):
        lines = block.splitlines()
        if len(lines) >= 2 and lines[0].startswith("event:"):
            events.append((lines[0][7:], json.loads(lines[1][6:])))
    assert any(kind == "stage" for kind, _ in events), events
    assert events[-1][0] == "result", response.text
    assert events[-1][1]["mode"] == "deterministic"
    assert client.post("/api/v2/agent/research/stream", json={**body, "mode": "llm"}).status_code == 503


def test_source_missing_and_existing_workbench(client):
    assert (
        client.get(
            "/api/v2/factors/dashboard", params={"start": "2020-01-01", "end": "2020-12-31"}
        ).status_code
        == 503
    )
    assert client.get("/workbench/").status_code == 200
    assert "/api/v1/report" in client.get("/openapi.json").json()["paths"]
    assert "/api/v2/compare" in client.get("/openapi.json").json()["paths"]


def test_explicit_local_provider(client, tmp_path, monkeypatch):
    path = tmp_path / "operator.csv"
    rows = ["series_id,date,value"]
    for n, series in enumerate(("DFII10", "DTWEXBGS", "T10YIE")):
        for i in range(1, 6):
            rows.append(f"{series},2020-01-0{i},{n + i}")
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    monkeypatch.setenv("ICERX_GOLD_FACTORS_CSV", str(path))
    response = client.get(
        "/api/v2/factors/dashboard", params={"start": "2020-01-01", "end": "2020-01-05", "window": 3}
    )
    assert response.status_code == 200, response.text
    for item in response.json()["readings"]:
        assert item["mode"] == "local_unverified"
        assert item["reference_count"] == 3 and len(item["source_sha256"]) == 64
    monkeypatch.setenv("ICERX_GOLD_FRED_API_KEY", "invalid-config")
    assert (
        client.get(
            "/api/v2/factors/dashboard", params={"start": "2020-01-01", "end": "2020-01-05", "source": "fred"}
        ).status_code
        == 503
    )


def test_opt_in_checkpoint_replays_exact_suffix_without_resimulation(client, monkeypatch):
    endpoint = "/api/v2/agent/research/stream"
    response = client.post(
        endpoint, json={"scenario": sample(), "retain_checkpoint": True, "question": "nonpublic sentinel"}
    )
    assert response.status_code == 200
    token = response.headers["x-goldmind-checkpoint"]
    frames = response.text.strip().split("\n\n")
    assert len(frames) == 9 and frames[-1].startswith("id: 9\nevent: result")
    assert "nonpublic sentinel" not in response.text

    def fail(*_):
        pytest.fail("Replay must not run a simulation")

    monkeypatch.setattr("icerx_gold.api.routes.simulate", fail)
    headers = {"X-GoldMind-Checkpoint": token, "Last-Event-ID": "3"}
    replay = client.get(endpoint, headers=headers)
    assert replay.status_code == 200
    assert replay.text.strip().split("\n\n") == frames[3:]
    assert replay.headers["cache-control"] == "no-store"
    assert client.get(endpoint, headers={**headers, "Last-Event-ID": "99"}).status_code == 422
    assert client.get(endpoint).status_code == 404


def test_durable_replay_across_app_instances(tmp_path, monkeypatch):
    monkeypatch.setenv("ICERX_GOLD_CHECKPOINT_DB", str(tmp_path / "checkpoints.sqlite"))
    endpoint = "/api/v2/agent/research/stream"
    with TestClient(create_app(edition_path=tmp_path / "editions.sqlite")) as first:
        response = first.post(
            endpoint,
            json={"scenario": sample(), "retain_checkpoint": True, "question": "private query sentinel"},
        )
    assert response.status_code == 200
    token = response.headers["x-goldmind-checkpoint"]
    database = (tmp_path / "checkpoints.sqlite").read_bytes()
    assert token.encode() not in database
    assert b"private query sentinel" not in database
    with TestClient(create_app(edition_path=tmp_path / "editions.sqlite")) as second:
        replay = second.get(endpoint, headers={"X-GoldMind-Checkpoint": token, "Last-Event-ID": "3"})
    assert replay.status_code == 200
    assert replay.text == "\n\n".join(response.text.split("\n\n")[3:])
