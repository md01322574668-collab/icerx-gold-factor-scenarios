"""Bounded API around the hypothetical simulation and evidence-review engines."""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from icerx_gold.agents import ResearchRequest, adapter_from_env, research_events
from icerx_gold.agents.checkpoints import CheckpointStore
from icerx_gold.cli._local import edition_path as default_edition_path
from icerx_gold.domain.exceptions import ProviderFetchError
from icerx_gold.domain.models import PolicyFeed
from icerx_gold.factors import FactorDashboard, dashboard, dashboard_async
from icerx_gold.providers import LocalCsvProvider, configured_fred
from icerx_gold.providers.policy import FederalReservePolicyProvider
from icerx_gold.scenarios import ScenarioRequest, ScenarioResult, simulate
from icerx_gold.scenarios.editions import EditionDiff, EditionMeta, EditionStore, StoredEdition

RouterMode = Literal["offline", "deterministic", "llm"]


class FreezeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario: ScenarioRequest


class ResearchBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario: ScenarioRequest
    question: str = Field(
        default="Review the assumptions, opposing cases and model limitations.", min_length=1, max_length=1000
    )
    mode: RouterMode = "offline"
    debate_rounds: int = Field(default=2, ge=1, le=3)
    retain_checkpoint: bool = False


def _sse(event: str, data: object) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(',', ':'))}\n\n"


def install_goldmind(app: FastAPI, *, edition_path: Path | None = None) -> None:
    """Register additive endpoints, preserving the v1/v2 historical interface."""
    policy_provider = FederalReservePolicyProvider()
    router = APIRouter(prefix="/api/v2", tags=["GoldMind scenario laboratory"])
    path = edition_path if edition_path is not None else default_edition_path()

    checkpoint_path = os.environ.get("ICERX_GOLD_CHECKPOINT_DB")
    checkpoints = CheckpointStore(path=Path(checkpoint_path) if checkpoint_path else None)
    stream_headers = {
        "Cache-Control": "no-store",
        "X-Accel-Buffering": "no",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
    }

    def editions() -> EditionStore:
        path.parent.mkdir(parents=True, exist_ok=True)
        return EditionStore(path)

    @router.get("/capabilities")
    def capabilities():
        return {
            "simulation": "hypothetical_only",
            "research_default": "deterministic",
            "llm_configured": bool(
                os.environ.get("ICERX_GOLD_LLM_MODEL") and os.environ.get("ICERX_GOLD_LLM_API_KEY")
            ),
            "factor_sources": {
                "csv": bool(os.environ.get("ICERX_GOLD_FACTORS_CSV")),
                "fred": bool(os.environ.get("ICERX_GOLD_FRED_API_KEY")),
            },
            "history": "/workbench/",
            "notes": "No live quotes or investment advice. External providers are explicitly selected.",
        }

    @router.post("/scenarios/simulate", response_model=ScenarioResult)
    def scenario(body: ScenarioRequest) -> ScenarioResult:
        try:
            return simulate(body)
        except (ValueError, ArithmeticError) as exc:
            raise HTTPException(status_code=422, detail="Invalid scenario assumptions.") from exc

    @router.get("/editions", response_model=list[EditionMeta])
    def list_editions(limit: Annotated[int, Query(ge=1, le=100)] = 20):
        return editions().list(limit=limit)

    @router.post("/editions", response_model=EditionMeta)
    def freeze(body: FreezeRequest):
        return editions().freeze(simulate(body.scenario))

    @router.get("/editions/compare", response_model=EditionDiff)
    def compare(
        a: Annotated[str, Query(min_length=1, max_length=128)],
        b: Annotated[str, Query(min_length=1, max_length=128)],
    ):
        try:
            return editions().compare(a, b)
        except KeyError as exc:
            raise HTTPException(404, "One or more editions do not exist.") from exc
        except ValueError as exc:
            raise HTTPException(422, "Invalid edition identifiers or unverifiable content.") from exc

    @router.get("/editions/{edition_id}", response_model=StoredEdition)
    def get_edition(edition_id: str):
        if len(edition_id) > 128:
            raise HTTPException(422, "Invalid edition identifier.")
        try:
            value = editions().get(edition_id)
        except ValueError as exc:
            raise HTTPException(422, "Invalid edition identifier or unverifiable content.") from exc
        if value is None:
            raise HTTPException(404, "Edition does not exist.")
        return value

    @router.get("/factors/dashboard", response_model=FactorDashboard)
    async def factors(
        start: date,
        end: date,
        window: Annotated[int, Query(ge=3, le=252)] = 60,
        source: Literal["csv", "fred"] | None = None,
    ):
        """Read only the operator-configured provider; never silently substitute a source."""
        if end < start or (end - start).days > 3660:
            raise HTTPException(422, "Provide an ordered observation range of at most ten years.")
        selected = source
        if selected is None and os.environ.get("ICERX_GOLD_FACTORS_CSV"):
            selected = "csv"
        try:
            if selected == "csv" and os.environ.get("ICERX_GOLD_FACTORS_CSV"):
                provider = LocalCsvProvider(Path(os.environ["ICERX_GOLD_FACTORS_CSV"]))
                return await asyncio.wait_for(
                    run_in_threadpool(dashboard, provider, start, end, window=window), timeout=35
                )
            if selected == "fred" and os.environ.get("ICERX_GOLD_FRED_API_KEY"):
                fred = configured_fred(
                    os.environ["ICERX_GOLD_FRED_API_KEY"], os.environ.get("ICERX_GOLD_FRED_CACHE")
                )
                return await asyncio.wait_for(dashboard_async(fred, start, end, window=window), timeout=35)
            raise HTTPException(
                503, "Selected factor provider is not configured; no alternative source was substituted."
            )
        except (ValueError, OSError, TimeoutError) as exc:
            raise HTTPException(503, "Factor observations unavailable from the selected source.") from exc

    @router.get("/context/policy-releases", response_model=PolicyFeed)
    async def policy_releases(limit: Annotated[int, Query(ge=1, le=20)] = 10):
        """Opt-in network read of recent official monetary-policy release metadata."""
        if os.environ.get("ICERX_GOLD_ENABLE_FED_POLICY") != "1":
            raise HTTPException(503, "The official policy release feed is not enabled.")
        try:
            return await asyncio.wait_for(run_in_threadpool(policy_provider.fetch, limit), timeout=12)
        except (ProviderFetchError, TimeoutError) as exc:
            raise HTTPException(503, "Official Federal Reserve release metadata is unavailable.") from exc

    @router.get("/agent/research/stream")
    async def replay_research(request: Request):
        # This unguessable bearer stays in a header, never a URL/access log.
        token = request.headers.get("x-goldmind-checkpoint", "")
        try:
            entry = checkpoints.find(token)
        except sqlite3.Error as exc:
            raise HTTPException(503, "Research checkpoint storage is unavailable.") from exc
        if entry is None:
            raise HTTPException(404, "Research checkpoint unavailable or expired.")
        raw = request.headers.get("last-event-id", "0")
        if not raw.isascii() or not raw.isdecimal() or len(raw) > 2 or int(raw) > len(entry.frames):
            raise HTTPException(422, "Invalid Last-Event-ID for this checkpoint.")
        return StreamingResponse(entry.read(int(raw)), media_type="text/event-stream", headers=stream_headers)

    @router.post("/agent/research/stream")
    async def research(body: ResearchBody, request: Request):
        if body.mode == "llm":
            try:
                adapter = adapter_from_env()
            except (RuntimeError, ValueError, ImportError) as exc:
                raise HTTPException(503, "LLM adapter unavailable or not configured.") from exc
            if adapter is None:
                raise HTTPException(
                    503, "LLM mode requires an explicitly configured adapter; no fallback was used."
                )
        else:
            adapter = None
        review = ResearchRequest(
            question=body.question,
            mode="llm" if adapter is not None else "deterministic",
            debate_rounds=body.debate_rounds,
        )
        if body.retain_checkpoint:
            try:
                token, checkpoint = checkpoints.open()
            except OverflowError as exc:
                raise HTTPException(
                    429, "Research checkpoint capacity reached; run without retention or retry later."
                ) from exc

            except sqlite3.Error as exc:
                raise HTTPException(503, "Research checkpoint storage is unavailable.") from exc

            async def capture():
                terminal_error = None
                try:
                    async with asyncio.timeout(60):
                        result = await run_in_threadpool(simulate, body.scenario)
                        async for event in research_events(review, result, adapter=adapter):
                            checkpoint.append(_sse(event.event, event.data))
                except Exception:
                    terminal_error = _sse(
                        "error", {"code": "checkpoint_failed", "message": "Research could not complete."}
                    )
                finally:
                    try:
                        checkpoint.terminate(terminal_error)
                    except sqlite3.Error:
                        # The original in-process client still sees the computed report.
                        # After a restart the durable prefix is reported as interrupted.
                        pass

            checkpoint.producer = asyncio.create_task(capture())
            return StreamingResponse(
                checkpoint.read(0),
                media_type="text/event-stream",
                headers={**stream_headers, "X-GoldMind-Checkpoint": token},
            )

        result = await run_in_threadpool(simulate, body.scenario)

        async def event_stream():
            try:
                async for event in research_events(review, result, adapter=adapter):
                    if await request.is_disconnected():
                        break
                    yield _sse(event.event, event.data)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - sanitize unexpected provider failures at protocol boundary
                # Never expose provider credentials or untrusted exception payloads.
                yield _sse(
                    "error",
                    {
                        "message": "Research could not complete; no alternative model or unsupported result was substituted."
                    },
                )

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers=stream_headers,
        )

    app.include_router(router)
