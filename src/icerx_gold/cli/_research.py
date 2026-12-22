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
