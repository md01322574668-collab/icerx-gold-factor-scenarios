"""Research request, direct report and resumable SSE transport."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from icerx_gold.agents import ResearchRequest, adapter_from_env
from icerx_gold.domain.research import ResearchReport
from icerx_gold.scenarios import ScenarioRequest, simulate

from ..deps import Checkpoints, Graph

RouterMode = Literal["offline", "deterministic", "llm"]
router = APIRouter(prefix="/api/v2", tags=["GoldMind research"])
STREAM_HEADERS = {
    "Cache-Control": "no-store",
    "X-Accel-Buffering": "no",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


class ResearchBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scenario: ScenarioRequest
    question: str = Field(
        default="Review the assumptions, opposing cases and model limitations.", min_length=1, max_length=1000
    )
    mode: RouterMode = "offline"
    debate_rounds: int = Field(default=2, ge=1, le=3)
    retain_checkpoint: bool = False
    language: Literal["en", "zh"] = "en"
    context: Literal["none", "official_news", "illustrative_news"] = "none"


def _sse(event: str, data: object) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(',', ':'))}\n\n"


def _review_options(body: ResearchBody):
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
        language=body.language,
        context=body.context,
    )
    return review, adapter


@router.post("/research/run", response_model=ResearchReport)
async def run_research(body: ResearchBody, graph: Graph):
    """Return the same validated final report without starting a retained stream."""
    if body.retain_checkpoint:
        raise HTTPException(422, "Checkpoint retention requires the streaming endpoint.")
    review, adapter = _review_options(body)
    try:
        async with asyncio.timeout(60):
            result = await run_in_threadpool(simulate, body.scenario)
            async for event in graph(review, result, adapter=adapter):
                if event.event == "result":
                    return ResearchReport.model_validate(event.data)
                if event.event == "error":
                    raise HTTPException(
                        503, "Research could not complete; no replacement result was substituted."
                    )
    except HTTPException:
        raise
    except (ValueError, TimeoutError, RuntimeError) as exc:
        raise HTTPException(
            503, "Research could not complete; no replacement result was substituted."
        ) from exc
    raise HTTPException(503, "Research ended without a validated result.")


@router.get("/research/stream")
@router.get("/agent/research/stream")
async def replay_research(request: Request, checkpoints: Checkpoints):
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
    return StreamingResponse(entry.read(int(raw)), media_type="text/event-stream", headers=STREAM_HEADERS)


@router.post("/research/stream")
@router.post("/agent/research/stream")
async def research(body: ResearchBody, request: Request, checkpoints: Checkpoints, graph: Graph):
    review, adapter = _review_options(body)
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
                    async for event in graph(review, result, adapter=adapter):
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
            headers={**STREAM_HEADERS, "X-GoldMind-Checkpoint": token},
        )

    result = await run_in_threadpool(simulate, body.scenario)

    async def event_stream():
        try:
            async for event in graph(review, result, adapter=adapter):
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
        headers=STREAM_HEADERS,
    )
