"""Opposing evidence-based cases using versioned role templates."""

from ..models import Finding, Language, ScenarioEvidence
from ..prompts import render_role
from .evidence import _finding, _format


def _debate(s: ScenarioEvidence, rounds: int, language: Language = "en") -> list[Finding]:
    last, base = s.fan[-1], s.request.base_price
    if language == "zh":
        up_cmp = "高于" if last.p95 > base else "不高于"
        down_cmp = "低于" if last.p05 < base else "不低于"
    else:
        up_cmp = "exceeds" if last.p95 > base else "does not exceed"
        down_cmp = "falls below" if last.p05 < base else "does not fall below"
    rows = [
        (
            {"upper": _format(last.p95), "baseline": _format(base), "comparison": up_cmp},
            {"lower": _format(last.p05), "baseline": _format(base), "comparison": down_cmp},
            ["E1", "E2"],
        ),
        (
            {"median": _format(last.p50)},
            {"p25": _format(last.p25), "p75": _format(last.p75)},
            ["E1", "E2", "E3"],
        ),
        ({}, {}, ["E3", "E4"]),
    ]
    return [
        item
        for i, (up, down, ids) in enumerate(rows[:rounds], 1)
        for item in (
            _finding("debate", "bull", render_role("bull", language, f"round{i}", **up), list(ids), i),
            _finding("debate", "bear", render_role("bear", language, f"round{i}", **down), list(ids), i),
        )
    ]
