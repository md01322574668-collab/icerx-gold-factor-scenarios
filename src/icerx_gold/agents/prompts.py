"""Versioned external role templates and bounded selector instructions."""

import json
import re
from functools import lru_cache
from importlib.resources import files
from string import Template

from ..domain.research import Language, Role

_ROLE_FILES: dict[Role, str] = {
    "quant": "quant_anchor.md",
    "sentiment": "sentiment_extractor.md",
    "bull": "bull_analyst.md",
    "bear": "bear_analyst.md",
    "strategist": "chief_strategist.md",
}


@lru_cache(maxsize=5)
def _role_sections(role: Role) -> dict[str, str]:
    source = files("icerx_gold.agents").joinpath("templates", _ROLE_FILES[role]).read_text(encoding="utf-8")
    entries = re.split(r"(?m)^## ((?:en|zh)\.[a-z0-9]+)\s*$", source)
    sections = dict(zip(entries[1::2], (part.strip() for part in entries[2::2])))
    if len(sections) * 2 != len(entries) - 1 or not all(sections.values()):
        raise ValueError("Invalid versioned role template sections.")
    return sections


def render_role(role: Role, output_language: Language, variant: str = "default", **values: str) -> str:
    """Render validated role assets. Never interpret supplied values as instructions."""
    return Template(_role_sections(role)[f"{output_language}.{variant}"]).substitute(values)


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
                evidence_id: descriptions.get(
                    evidence_id, "attributed context metadata, not sentiment or shock evidence"
                )
                for evidence_id in evidence_ids
            },
        }
    )
    instructions = selector_prompt()
    return [{"role": "system", "content": instructions}, {"role": "user", "content": allowed}]
