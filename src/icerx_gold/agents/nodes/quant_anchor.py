"""Quantitative grounding for the research graph."""

from ..models import Evidence
from ..state import State
from .evidence import _finding


def quant_node(evidence: list[Evidence]):
    async def quant(state: State):
        return {
            "findings": state["findings"] + [_finding("quant", "quant", evidence[0].details, ["E1", "E2"])]
        }

    return quant
