"""Deterministic interpretation and optional constrained evidence selection."""

from ..llm import AdapterError, ModelAdapter, ModelChoice
from ..models import ResearchRequest
from ..state import State
from .evidence import _finding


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


def strategist_node(request: ResearchRequest, adapter: ModelAdapter | None, allowed_ids: list[str]):
    intent = _intent(request.question)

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

    return strategist
