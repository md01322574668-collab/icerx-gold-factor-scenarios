"""Typed research graph state."""

from typing import TypedDict

from .models import Finding, Language


class State(TypedDict):
    language: Language
    findings: list[Finding]
    emphasis: str
    selected: list[str]
