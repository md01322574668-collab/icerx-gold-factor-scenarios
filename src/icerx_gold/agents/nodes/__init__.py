"""Assemble independently testable bounded research nodes."""

from ..llm import ModelAdapter
from ..models import ResearchRequest, ScenarioEvidence
from ..state import State
from .debate import _debate
from .evidence import _evidence as _evidence
from .quant_anchor import quant_node
from .sentiment import sentiment_node
from .strategist import strategist_node


def _nodes(s: ScenarioEvidence, request: ResearchRequest, adapter: ModelAdapter | None):
    evidence = _evidence(s)

    async def debate(state: State):
        return {"findings": state["findings"] + _debate(s, request.debate_rounds)}

    return {
        "quant": quant_node(evidence),
        "sentiment": sentiment_node(evidence),
        "debate": debate,
        "strategist": strategist_node(request, adapter, [item.id for item in evidence]),
    }
