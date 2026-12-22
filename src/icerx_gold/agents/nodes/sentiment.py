"""Scope-aware context analyst: no unsupported sentiment or shock estimates."""

from ..models import Evidence, Language
from ..prompts import render_role
from ..state import State
from .evidence import _finding


def sentiment_node(evidence: list[Evidence], language: Language = "en"):
    async def sentiment(state: State):
        ids = [item.id for item in evidence[3:]]
        content = render_role("sentiment", language, context_details=evidence[3].details)
        # The concrete, attributed titles are separately listed in the evidence panel.
        return {"findings": state["findings"] + [_finding("sentiment", "sentiment", content, ids)]}

    return sentiment
