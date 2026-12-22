"""Share the deterministic research pipeline; adapters never accept LLM/URL settings."""

from __future__ import annotations

from icerx_gold.agents import ResearchRequest, research_events
from icerx_gold.scenarios import ScenarioRequest, simulate


async def offline_research(
    scenario: ScenarioRequest | None = None, rounds: int = 1, question: str = ""
) -> dict:
    payload = ResearchRequest(question=question, mode="deterministic", debate_rounds=rounds)
    verified = simulate(scenario or ScenarioRequest())
    async for frame in research_events(payload, verified):
        if frame.event == "result":
            return frame.data
        if frame.event == "error":
            raise ValueError("Deterministic research did not complete.")
    raise ValueError("Research returned no complete report.")


def markdown_report(report: dict) -> str:
    """Render a reproducible report without external market claims or the original question."""
    lines = [
        "# GoldMind scenario research",
        "",
        "**Mode:** deterministic hypothetical scenario",
        "",
        f"**Run:** `{report['run_sha256']}`",
        "",
    ]
    if edition := report.get("edition"):
        lines.extend([f"**Scenario edition:** `{edition['edition_id']}`", ""])
    lines.extend(["## Evidence review", "", report["answer"], "", "## Research roles", ""])
    for item in report["findings"]:
        evidence = ", ".join(item["evidence_ids"])
        lines.append(f"- **{item['role'].title()}**: {item['text']} ({evidence})")
    lines.extend(["", "## Interpretation", "", report["disclaimer"], ""])
    return "\n".join(lines)
