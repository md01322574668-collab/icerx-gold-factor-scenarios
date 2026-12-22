"""Scope-aware context: missing observations remain explicit."""

from ..models import Evidence
from ..state import State
from .evidence import _finding


def sentiment_node(evidence: list[Evidence]):
    async def sentiment(state: State):
        return {
            "findings": state["findings"] + [_finding("sentiment", "sentiment", evidence[3].details, ["E4"])]
        }

    return sentiment
