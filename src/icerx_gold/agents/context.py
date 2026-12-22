"""Opt-in, attributed publication metadata; no inference from headline text."""

from __future__ import annotations

import asyncio
import os
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from ..domain.exceptions import ProviderFetchError
from .models import Evidence, ResearchRequest, ScenarioEvidence

if TYPE_CHECKING:
    from ..providers.news import NewsFeed, OfficialNewsProvider

_news_provider: OfficialNewsProvider | None = None


def _metadata_evidence(
    feed: NewsFeed, request: ResearchRequest, s: ScenarioEvidence
) -> tuple[str, list[Evidence]]:
    chinese = request.language == "zh"
    illustrative = feed.mode == "illustrative_news"
    sources = {source.publisher: source for source in feed.sources}
    records: list[Evidence] = []
    for i, item in enumerate(feed.items[:3], 5):
        title = " ".join(item.title.split())[:300]
        publisher = " ".join(item.publisher.split())[:100]
        src = sources.get(item.publisher)
        timestamp = item.published_at.isoformat() if item.published_at and not illustrative else None
        recorded_at = item.recorded_at.isoformat() if not illustrative else None
        if not illustrative and (src is None or not item.source_url):
            raise ProviderFetchError("Missing context provenance.")
        if item.source_url and not illustrative:
            parsed = urlsplit(item.source_url)
            if parsed.scheme != "https" or parsed.hostname not in {"www.federalreserve.gov", "www.gov.uk"}:
                raise ProviderFetchError("Unexpected official context hostname.")
        context_label = (
            "合成演示（非真实事件）" if chinese else "Synthetic illustration (not an actual event)"
        )
        if not illustrative:
            context_label = "官方发布元数据" if chinese else "Official publication metadata"
        details = f"{context_label} — {publisher}: {title}"
        if recorded_at:
            time_labels = {"published": "Published", "updated": "Updated"}
            if chinese:
                time_labels = {"published": "发布", "updated": "更新"}
            details += f" ({time_labels[item.time_basis]}: {recorded_at})"
        if chinese:
            details += "。仅展示归属与记录时间，不推断事件冲击、情绪或价格方向。"
        else:
            details += ". Attributed metadata only; no inferred event shock, sentiment or price direction."
        records.append(
            Evidence(
                id=f"E{i}",
                label=context_label,
                title=title,
                url=None if illustrative else str(item.source_url),
                published_at=timestamp,
                recorded_at=recorded_at,
                time_basis=item.time_basis,
                retrieved_at=None if illustrative or src is None else src.acquired_at.isoformat(),
                source_sha256=None if illustrative or src is None else src.content_sha256,
                details=details,
                source_mode="illustrative_news" if illustrative else "official_news_metadata",
                run_sha256=s.run_sha256,
            )
        )
    if illustrative:
        note = (
            "仅展示合成新闻样例，并非真实历史事件或当前新闻。无外部调用，不据此调整情景参数或判断市场情绪。"
            if chinese
            else "Synthetic news examples only; not actual historical events or current news. No external call, "
            "scenario recalibration, or market sentiment inference."
        )
    else:
        count = len(records)
        publisher_names = ", ".join(source.publisher for source in feed.sources)
        if not feed.sources:
            raise ProviderFetchError("Missing official context source manifest.")
        # Preserve source provenance even for a successful feed with zero matching records.
        observed_hosts: set[str] = set()
        for source in feed.sources:
            parsed = urlsplit(source.source_url)
            if parsed.scheme != "https" or parsed.hostname not in {"www.federalreserve.gov", "www.gov.uk"}:
                raise ProviderFetchError("Unexpected official context source.")
            observed_hosts.add(parsed.hostname)
            attribution = ""
            if parsed.hostname == "www.gov.uk":
                attribution = (
                    " 英国王室版权，开放政府许可证 v3。"
                    if chinese
                    else " Crown copyright, Open Government Licence v3."
                )
            records.append(
                Evidence(
                    id=f"E{5 + len(records)}",
                    label="来源清单" if chinese else "Source manifest",
                    title=source.publisher,
                    url=source.source_url,
                    retrieved_at=source.acquired_at.isoformat(),
                    source_sha256=source.content_sha256,
                    details=(
                        (
                            f"官方元数据来源：{source.publisher}。无匹配记录不代表没有相关事件。"
                            if chinese
                            else f"Official metadata source: {source.publisher}. "
                            "No matching feed record does not establish an absence of developments."
                        )
                        + attribution
                    ),
                    source_mode="official_news_metadata",
                    run_sha256=s.run_sha256,
                )
            )
        if chinese:
            note = (
                f"72 小时官方发布窗口（UTC）：{feed.window_start.isoformat()} 至 {feed.window_end.isoformat()}。"
                f"来源：{publisher_names}；列示 {count} 条发布或更新元数据；不代表新闻全量，也不推断市场情绪或因子冲击。"
                "未使用此信息校准情景。"
            )
        else:
            note = (
                f"Official 72-hour publication window (UTC): {feed.window_start.isoformat()} to "
                f"{feed.window_end.isoformat()}. Sources: {publisher_names}. Displaying {count} attributed publication or update records; "
                "not exhaustive news coverage or inferred sentiment/factor shocks. "
                "No scenario recalibration was made."
            )
        if observed_hosts != {"www.federalreserve.gov", "www.gov.uk"}:
            unavailable = []
            if "www.federalreserve.gov" not in observed_hosts:
                unavailable.append("美联储" if chinese else "Federal Reserve")
            if "www.gov.uk" not in observed_hosts:
                unavailable.append("英国外交发展部" if chinese else "UK FCDO")
            note += (
                f" 未获得来源：{'、'.join(unavailable)}；未替换数据。"
                if chinese
                else f" Unavailable sources: {', '.join(unavailable)}; no replacement was used."
            )
    return note, records


async def load_context(request: ResearchRequest, s: ScenarioEvidence) -> tuple[str | None, list[Evidence]]:
    """Fetch only when explicitly requested and operator-enabled; never silently replace an official source."""
    global _news_provider
    if request.context == "none":
        return None, []
    if request.context == "illustrative_news":
        from ..providers.news import illustrative_news

        return _metadata_evidence(illustrative_news(), request, s)
    chinese = request.language == "zh"
    if os.environ.get("ICERX_GOLD_ENABLE_OFFICIAL_NEWS") != "1":
        return (
            "未启用官方新闻源。没有获取新闻，也未替换为模拟新闻；无法据此判断情绪。"
            if chinese
            else "Official news was not enabled. No news was fetched or substituted; sentiment remains unmeasured.",
            [],
        )
    try:
        from ..providers.news import OfficialNewsProvider

        if _news_provider is None:
            _news_provider = OfficialNewsProvider()
        feed = await asyncio.wait_for(
            asyncio.to_thread(_news_provider.fetch_recent, hours=72, limit=3), timeout=35
        )
        if feed.mode != "official_news_metadata":
            raise ProviderFetchError("Unexpected context mode.")
        return _metadata_evidence(feed, request, s)
    except (ProviderFetchError, TimeoutError, OSError, ValueError):
        return (
            "官方发布源不可用；未切换数据源、未生成新闻，也未据此调整情景。"
            if chinese
            else "Official publication metadata was unavailable. No alternative source, invented news, "
            "or scenario recalibration was used.",
            [],
        )
