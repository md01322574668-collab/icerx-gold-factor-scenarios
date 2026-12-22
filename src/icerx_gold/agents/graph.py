"""Four auditable research stages, backed by application-owned scenario facts."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from contextlib import nullcontext
from math import isclose
from typing import TypedDict

from pydantic import BaseModel, ValidationError

from .llm import AdapterError, ModelAdapter, ModelChoice
from .models import (
    EventKind,
    Evidence,
    Finding,
    ResearchEvent,
    ResearchRequest,
    Role,
    ScenarioEvidence,
    Stage,
)

STAGES: tuple[Stage, ...] = ("quant", "sentiment", "debate", "strategist")
DISCLAIMER = "Educational, hypothetical scenario interpretation only. Not a market forecast, probability of a real outcome, or investment recommendation."


class State(TypedDict):
    findings: list[Finding]
    emphasis: str
    selected: list[str]


def _format(value: float) -> str:
    # Keep display readable without changing evidence values used by the engine.
    return f"{value:,.6f}".rstrip("0").rstrip(".")


def _intent(question: str) -> str:
    # User prose is not a tool instruction and never leaves this process.
    q = question.casefold()
    if any(x in q for x in ("uncertainty", "limitations", "caveat", "不确定", "局限")):
        return "uncertainty"
    if any(x in q for x in ("upside", "上行")):
        return "upside"
    if any(x in q for x in ("downside", "下行")):
        return "downside"
    return "balance"


def _evidence(s: ScenarioEvidence) -> list[Evidence]:
    request, last = s.request, s.fan[-1]
    contributions = [
        f"{f.name}: {_format(f.shock_pct * f.elasticity)} percentage points" for f in request.factors
    ]
    explanation = "; ".join(contributions) if contributions else "No factor adjustments supplied"
    return [
        Evidence(
            id="E1",
            label="Final-period quantiles",
            title="Deterministic scenario output",
            details=f"Month {last.month} · p05 {_format(last.p05)} · p25 {_format(last.p25)} · "
            f"p50 {_format(last.p50)} · p75 {_format(last.p75)} · p95 {_format(last.p95)}. "
            "These are synthetic path quantiles, not probabilities of market outcomes.",
            source_mode="hypothetical_simulation",
            run_sha256=s.run_sha256,
        ),
        Evidence(
            id="E2",
            label="Baseline and volatility",
            title="Supplied scenario assumptions",
            details=f"Baseline {_format(request.base_price)}; annual drift assumption "
            f"{_format(request.annual_drift_pct)}%; annual volatility assumption "
            f"{_format(request.annual_volatility_pct)}%; horizon {request.horizon_months} month(s). "
            "These are inputs, not independently verified market observations.",
            source_mode="supplied_assumptions",
            run_sha256=s.run_sha256,
        ),
        Evidence(
            id="E3",
            label="Effective drift",
            title="Applied scenario formula",
            details=f"Effective annual drift {_format(s.effective_annual_drift_pct)}%. "
            f"Assumed contributions (shock × elasticity): {explanation}. "
            "The result describes an explicit sensitivity, not attribution of historical price movement.",
            source_mode="hypothetical_simulation",
            run_sha256=s.run_sha256,
        ),
        Evidence(
            id="E4",
            label="Evidence boundary",
            title="Research scope",
            details="This workflow did not fetch or verify news, positioning, policy announcements, "
            "or tradable market prices. It makes no statement about current sentiment.",
            source_mode="scope_limit",
            run_sha256=s.run_sha256,
        ),
    ]


def _finding(stage: Stage, role: Role, text: str, ids: list[str], round_no: int | None = None) -> Finding:
    return Finding(stage=stage, role=role, text=text, evidence_ids=ids, round=round_no)


def _debate(s: ScenarioEvidence, rounds: int) -> list[Finding]:
    last, base = s.fan[-1], s.request.base_price
    rows = [
        (
            (
                f"The upper simulated endpoint is {_format(last.p95)}. It "
                f"{'exceeds' if last.p95 > base else 'does not exceed'} the supplied baseline of {_format(base)}. "
                "An upside path is conditional on the inputs, not a claim about direction."
            ),
            (
                f"The lower simulated endpoint is {_format(last.p05)}. It "
                f"{'falls below' if last.p05 < base else 'does not fall below'} the supplied baseline of {_format(base)}. "
                "This is not a price floor."
            ),
            ["E1", "E2"],
        ),
        (
            (
                f"The modeled median is {_format(last.p50)}. The central output is interpretable only "
                "together with the drift and volatility assumptions, not as a price target."
            ),
            (
                f"The modeled middle half runs from {_format(last.p25)} to {_format(last.p75)}. "
                "The path spread does not quantify real-world model error."
            ),
            ["E1", "E2", "E3"],
        ),
        (
            (
                "The reported effective drift is the engine's conditional input summary. "
                "Different user-selected assumptions can reverse the interpretation."
            ),
            (
                "No independently verified positioning, sentiment, or external shock data "
                "are in the record. No directional call follows."
            ),
            ["E3", "E4"],
        ),
    ]
    return [
        item
        for i, (up, down, ids) in enumerate(rows[:rounds], 1)
        for item in (
            _finding("debate", "bull", up, list(ids), i),
            _finding("debate", "bear", down, list(ids), i),
        )
    ]


def _nodes(s: ScenarioEvidence, request: ResearchRequest, adapter: ModelAdapter | None):
    evidence = _evidence(s)
    intent = _intent(request.question)
    allowed_ids = [item.id for item in evidence]

    async def quant(state: State):
        return {
            "findings": state["findings"] + [_finding("quant", "quant", evidence[0].details, ["E1", "E2"])]
        }

    async def sentiment(state: State):
        return {
            "findings": state["findings"] + [_finding("sentiment", "sentiment", evidence[3].details, ["E4"])]
        }

    async def debate(state: State):
        return {"findings": state["findings"] + _debate(s, request.debate_rounds)}

    async def strategist(state: State):
        selected = list(allowed_ids)
        emphasis = intent
        if request.mode == "llm":
            if adapter is None:
                raise AdapterError(
                    "LLM mode is not configured. Select deterministic mode to run without a key."
                )
            choice = ModelChoice.model_validate(
                await adapter.choose(intent=intent, evidence_ids=list(allowed_ids))
            )
            selected, emphasis = choice.evidence_ids, choice.focus
            if len(set(selected)) != len(selected) or not set(selected).issubset(allowed_ids):
                raise AdapterError("The configured model selected unknown or repeated evidence.")
        elif request.mode == "replay":
            # Scripted deterministic acceptance example, never a model record.
            selected = ["E4", "E1", "E2", "E3"]
            emphasis = "uncertainty"
        interpretation = {
            "balance": "Read the upper and lower modeled endpoints together, then inspect the assumptions.",
            "upside": "Inspect the upper modeled endpoint without treating it as a target; review the lower endpoint too.",
            "downside": "Inspect the lower modeled endpoint without treating it as a floor; review the upper endpoint too.",
            "uncertainty": "Prioritize what was not measured, then compare the conditional outcomes and assumptions.",
        }[emphasis]
        return {
            "emphasis": emphasis,
            "selected": selected,
            "findings": state["findings"]
            + [_finding("strategist", "strategist", interpretation, ["E1", "E2", "E4"])],
        }

    return {"quant": quant, "sentiment": sentiment, "debate": debate, "strategist": strategist}


def _stream(nodes, state: State):
    try:
        from langgraph.graph import END, START, StateGraph
        from langsmith import tracing_context
    except ImportError:
        return _builtin(nodes, state), "builtin_state_machine", nullcontext()
    graph = StateGraph(State)
    for stage in STAGES:
        graph.add_node(stage, nodes[stage])
    for first, second in zip((START, *STAGES), (*STAGES, END)):
        graph.add_edge(first, second)
    # Do not store checkpoints or create any external tracing calls.
    return graph.compile().astream(state, stream_mode="updates"), "langgraph", tracing_context(enabled=False)


async def _builtin(nodes, state: State):
    for stage in STAGES:
        delta = await nodes[stage](state)
        state.update(delta)
        yield {stage: delta}


def _event(event: EventKind, **payload) -> ResearchEvent:
    return ResearchEvent(event=event, data=payload)


async def research_events(
    request: ResearchRequest | Mapping,
    simulation: BaseModel | Mapping,
    *,
    adapter: ModelAdapter | None = None,
) -> AsyncIterator[ResearchEvent]:
    """Stream typed stage/snapshot/result events, never hidden reasoning.

    The API should pass the output of the local scenario engine, not a raw
    request's purported results. Numeric values do not come from any text or LLM.
    Invalid inputs and unavailable LLM execution produce an explicit error event.
    """
    try:
        options = request if isinstance(request, ResearchRequest) else ResearchRequest.model_validate(request)
        data = simulation.model_dump(mode="json") if isinstance(simulation, BaseModel) else simulation
        s = ScenarioEvidence.model_validate(data)
        expected = s.request.annual_drift_pct + sum(f.shock_pct * f.elasticity for f in s.request.factors)
        if not isclose(expected, s.effective_annual_drift_pct, rel_tol=1e-12, abs_tol=1e-12):
            raise ValueError("inconsistent effective annual drift")
    except (TypeError, ValueError):
        yield _event(
            "error",
            code="invalid_research_input",
            message="A validated hypothetical scenario result and a valid research request are required.",
        )
        return
    mode = options.mode
    if mode == "llm" and adapter is None:
        yield _event(
            "error",
            mode=mode,
            code="llm_unconfigured",
            message="LLM mode is not configured. Deterministic mode needs no key.",
        )
        return

    evidence = _evidence(s)
    state: State = {"findings": [], "emphasis": "balance", "selected": []}
    updates, engine, tracing = _stream(_nodes(s, options, adapter), state.copy())
    try:
        with tracing:
            for stage in STAGES:
                yield _event("stage", mode=mode, stage=stage, status="started", engine=engine)
                update = await anext(updates)
                old_count = len(state["findings"])
                state.update(update[stage])
                yield _event(
                    "snapshot",
                    mode=mode,
                    stage=stage,
                    status="completed",
                    findings=[f.model_dump(mode="json") for f in state["findings"][old_count:]],
                    evidence=[e.model_dump(mode="json") for e in evidence],
                    run_sha256=s.run_sha256,
                )
    except (AdapterError, ValidationError):
        yield _event(
            "error",
            mode=mode,
            code="llm_invalid_result",
            message="Configured model failed validation or was unavailable. No LLM result was produced.",
        )
        return
    finally:
        await updates.aclose()

    labels = {
        "deterministic": "Deterministic evidence review; no model was used.",
        "replay": "Scripted offline research replay; not recorded model output.",
        "llm": "Configured model selected emphasis and citations only. Facts and prose use application-owned evidence.",
    }
    order = state["selected"] + [e.id for e in evidence if e.id not in state["selected"]]
    ordered = sorted(evidence, key=lambda e: order.index(e.id))
    answer = "\n\n".join(
        [
            labels[mode],
            state["findings"][-1].text + " [E1] [E2] [E4]",
            *[f"{item.details} [{item.id}]" for item in ordered],
            DISCLAIMER,
        ]
    )
    yield _event(
        "result",
        mode=mode,
        engine=engine,
        answer=answer,
        emphasis=state["emphasis"],
        model_used=mode == "llm",
        evidence=[e.model_dump(mode="json") for e in ordered],
        stages=list(STAGES),
        debate_rounds=options.debate_rounds,
        findings=[x.model_dump(mode="json") for x in state["findings"]],
        run_sha256=s.run_sha256,
        disclaimer=DISCLAIMER,
    )
