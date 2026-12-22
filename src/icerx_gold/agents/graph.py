"""Four auditable research stages, backed by application-owned scenario facts."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from contextlib import nullcontext

from pydantic import BaseModel, ValidationError

from ..domain.models import ScenarioResult
from ..domain.research import ResearchReport
from ..scenarios.engine import simulate
from .context import load_context
from .llm import AdapterError, ModelAdapter
from .models import (
    EventKind,
    ResearchEvent,
    ResearchRequest,
    ScenarioEvidence,
    Stage,
)
from .nodes import _evidence, _nodes
from .state import State

STAGES: tuple[Stage, ...] = ("quant", "sentiment", "debate", "strategist")
DISCLAIMER = "Educational, hypothetical scenario interpretation only. Not a market forecast, probability of a real outcome, or investment recommendation."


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
        candidate = ScenarioResult.model_validate(data)
        if simulate(candidate.request) != candidate:
            raise ValueError("Scenario result does not match its deterministic engine.")
        s = ScenarioEvidence.model_validate(candidate.model_dump(mode="json"))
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
            message=(
                "未配置 LLM 模式；确定性模式无需密钥。"
                if options.language == "zh"
                else "LLM mode is not configured. Deterministic mode needs no key."
            ),
        )
        return

    context_details, context_evidence = await load_context(options, s)
    evidence = _evidence(s, options.language, context_details, context_evidence)
    state: State = {"language": options.language, "findings": [], "emphasis": "balance", "selected": []}
    updates, engine, tracing = _stream(_nodes(s, options, adapter, evidence), state.copy())
    try:
        with tracing:
            for stage in STAGES:
                yield _event(
                    "stage",
                    mode=mode,
                    stage=stage,
                    status="started",
                    engine=engine,
                    language=options.language,
                )
                update = await anext(updates)
                old_count = len(state["findings"])
                state.update(update[stage])
                yield _event(
                    "snapshot",
                    mode=mode,
                    language=options.language,
                    context=options.context,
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
            message=(
                "配置的模型验证失败或不可用，未生成模型结果。"
                if options.language == "zh"
                else "Configured model failed validation or was unavailable. No LLM result was produced."
            ),
        )
        return
    finally:
        await updates.aclose()

    labels = {
        "deterministic": "Deterministic evidence review; no model was used.",
        "replay": "Scripted offline research replay; not recorded model output.",
        "llm": "Configured model selected emphasis and citations only. Facts and prose use application-owned evidence.",
    }
    disclaimer = DISCLAIMER
    if options.language == "zh":
        labels = {
            "deterministic": "确定性证据审阅；未调用模型。",
            "replay": "离线脚本演示；非真实模型输出。",
            "llm": "配置的模型仅选择分析重点和引用，事实与文本由应用内证据生成。",
        }
        disclaimer = "仅用于教育与假设情景解释；并非市场预测、现实结果概率或投资建议。"
    order = state["selected"] + [e.id for e in evidence if e.id not in state["selected"]]
    ordered = sorted(evidence, key=lambda e: order.index(e.id))
    answer = "\n\n".join(
        [
            labels[mode],
            state["findings"][-1].text + " [E1] [E2] [E4]",
            *[f"{item.details} [{item.id}]" for item in ordered],
            disclaimer,
        ]
    )
    report = ResearchReport(
        mode=mode,
        engine=engine,
        language=options.language,
        context=options.context,
        answer=answer,
        emphasis=state["emphasis"],
        model_used=mode == "llm",
        evidence=ordered,
        stages=list(STAGES),
        debate_rounds=options.debate_rounds,
        findings=state["findings"],
        run_sha256=s.run_sha256,
        disclaimer=disclaimer,
    )
    yield ResearchEvent(event="result", data=report.model_dump(mode="json"))
