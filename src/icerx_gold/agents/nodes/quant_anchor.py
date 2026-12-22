"""Quantitative grounding for the research graph."""

from ..models import Evidence, Language
from ..prompts import render_role
from ..state import State
from .evidence import _finding


def quant_node(evidence: list[Evidence], language: Language = "en"):
    async def quant(state: State):
        text = render_role("quant", language, quantile_details=evidence[0].details)
        return {"findings": state["findings"] + [_finding("quant", "quant", text, ["E1", "E2"])]}

    return quant
