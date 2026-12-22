"""Typed research graph state."""

from typing import TypedDict

from .models import Finding


class State(TypedDict):
    findings: list[Finding]
    emphasis: str
    selected: list[str]
