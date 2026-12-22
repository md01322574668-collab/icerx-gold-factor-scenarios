"""Share the deterministic research pipeline; adapters never accept LLM/URL settings."""

from __future__ import annotations

from icerx_gold.agents import ResearchRequest, research_events
from icerx_gold.domain.research import ContextMode, Language
from icerx_gold.scenarios import ScenarioRequest, simulate


async def offline_research(
    scenario: ScenarioRequest | None = None,
    rounds: int = 1,
    question: str = "",
    *,
    language: Language = "en",
    context: ContextMode = "none",
) -> dict:
    payload = ResearchRequest(
        question=question, mode="deterministic", debate_rounds=rounds, language=language, context=context
    )
    verified = simulate(scenario or ScenarioRequest())
    async for frame in research_events(payload, verified):
        if frame.event == "result":
            return frame.data
        if frame.event == "error":
            raise ValueError("Deterministic research did not complete.")
    raise ValueError("Research returned no complete report.")


def markdown_report(report: dict) -> str:
    """Render a reproducible report without external market claims or the original question."""
    # Escape Markdown metacharacters in externally sourced title metadata to
    # prevent a title from becoming a link, HTML tag, or other active markup.
    import re

    def literal(text: str) -> str:
        return re.sub(r"([\\`*_{}\[\]()<>])", r"\\\1", text)

    chinese = report.get("language") == "zh"
    labels = (
        {
            "title": "GoldMind 情景研究",
            "mode": "模式",
            "description": "确定性假设情景",
            "run": "运行标识",
            "edition": "情景版本",
            "evidence": "证据审阅",
            "roles": "研究角色",
            "interpretation": "解释与限制",
        }
        if chinese
        else {
            "title": "GoldMind scenario research",
            "mode": "Mode",
            "description": "deterministic hypothetical scenario",
            "run": "Run",
            "edition": "Scenario edition",
            "evidence": "Evidence review",
            "roles": "Research roles",
            "interpretation": "Interpretation",
        }
    )
    role_names = {
        "quant": "量化锚定",
        "sentiment": "上下文",
        "bull": "多头",
        "bear": "空头",
        "strategist": "策略",
    }
    context_sources = [
        item
        for item in report["evidence"]
        if item["source_mode"] in {"official_news_metadata", "illustrative_news"}
    ]
    answer = report["answer"]
    # The existing answer is application-generated. Protect precisely the
    # untrusted context fields when embedding it in a Markdown report.
    for item in context_sources:
        answer = answer.replace(item["details"], literal(item["details"]))
    lines = [
        f"# {labels['title']}",
        "",
        f"**{labels['mode']}:** {labels['description']}",
        "",
        f"**{labels['run']}:** `{report['run_sha256']}`",
        "",
    ]
    if edition := report.get("edition"):
        lines.extend([f"**{labels['edition']}:** `{edition['edition_id']}`", ""])
    lines.extend([f"## {labels['evidence']}", "", answer, "", f"## {labels['roles']}", ""])
    for item in report["findings"]:
        evidence = ", ".join(item["evidence_ids"])
        role = role_names[item["role"]] if chinese else item["role"].title()
        lines.append(f"- **{role}**: {item['text']} ({evidence})")
    if context_sources:
        lines.extend(["", "## 发布元数据来源" if chinese else "## Publication metadata sources", ""])
        for item in context_sources:
            if item["url"]:
                lines.append(
                    f"- {item['id']}: {literal(item['title'])} — <{item['url']}> · {item['retrieved_at']}"
                )
    lines.extend(["", f"## {labels['interpretation']}", "", report["disclaimer"], ""])
    return "\n".join(lines)
