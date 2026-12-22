"""Opposing evidence-based cases across bounded rounds."""

from ..models import Finding, ScenarioEvidence
from .evidence import _finding, _format


def _debate(s: ScenarioEvidence, rounds: int) -> list[Finding]:
    last, base = s.fan[-1], s.request.base_price
    rows = [
        (
            (
                f"The upper simulated endpoint is {_format(last.p95)}. It "
                f"{'exceeds' if last.p95 > base else 'does not exceed'} the supplied baseline of {_format(base)}. "
                "An upside path is conditional on the inputs, not a claim about direction."
            ),
            (
                f"The lower simulated endpoint is {_format(last.p05)}. It "
                f"{'falls below' if last.p05 < base else 'does not fall below'} the supplied baseline of {_format(base)}. "
                "This is not a price floor."
            ),
            ["E1", "E2"],
        ),
        (
            (
                f"The modeled median is {_format(last.p50)}. The central output is interpretable only "
                "together with the drift and volatility assumptions, not as a price target."
            ),
            (
                f"The modeled middle half runs from {_format(last.p25)} to {_format(last.p75)}. "
                "The path spread does not quantify real-world model error."
            ),
            ["E1", "E2", "E3"],
        ),
        (
            (
                "The reported effective drift is the engine's conditional input summary. "
                "Different user-selected assumptions can reverse the interpretation."
            ),
            (
                "No independently verified positioning, sentiment, or external shock data "
                "are in the record. No directional call follows."
            ),
            ["E3", "E4"],
        ),
    ]
    return [
        item
        for i, (up, down, ids) in enumerate(rows[:rounds], 1)
        for item in (
            _finding("debate", "bull", up, list(ids), i),
            _finding("debate", "bear", down, list(ids), i),
        )
    ]
