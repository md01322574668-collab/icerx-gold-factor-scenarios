"""Minimal external prompt: no user prose, source observations or URLs."""

import json
from functools import lru_cache
from importlib.resources import files


@lru_cache(maxsize=1)
def selector_prompt() -> str:
    return (
        files("icerx_gold.agents")
        .joinpath("templates/evidence_selector.md")
        .read_text(encoding="utf-8")
        .strip()
    )


def selector_messages(intent: str, evidence_ids: list[str]) -> list[dict[str, str]]:
    descriptions = {
        "E1": "simulated outcome range",
        "E2": "baseline and volatility assumptions",
        "E3": "assumed factor sensitivities",
        "E4": "limitations and missing evidence",
    }
    allowed = json.dumps(
        {
            "intent": intent,
            "allowed_evidence": {
                evidence_id: descriptions[evidence_id]
                for evidence_id in evidence_ids
                if evidence_id in descriptions
            },
        }
    )
    instructions = selector_prompt()
    return [{"role": "system", "content": instructions}, {"role": "user", "content": allowed}]
