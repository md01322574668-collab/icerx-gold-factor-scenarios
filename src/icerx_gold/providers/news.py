"""Recent attributed official publication/update metadata, not a global news wire."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from threading import Lock
from time import monotonic
from typing import Literal
from xml.etree import ElementTree

from pydantic import BaseModel, ConfigDict, Field

from ..domain.exceptions import ProviderFetchError
from ..infrastructure.http import BoundedHttp
from .policy import FederalReservePolicyProvider

_ATOM = "{http://www.w3.org/2005/Atom}"
_FCDO_ENDPOINT = "https://www.gov.uk/search/news-and-communications.atom"
_FCDO_PARAMS = {"organisations[]": "foreign-commonwealth-development-office"}
_FCDO_SOURCE = _FCDO_ENDPOINT + "?organisations%5B%5D=foreign-commonwealth-development-office"
_FCDO_PUBLISHER = "UK Foreign, Commonwealth & Development Office"
_MAX_BYTES = 512 * 1024
_MAX_ENTRIES = 100


class NewsItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    title: str = Field(min_length=1, max_length=400)
    publisher: str = Field(min_length=1, max_length=100)
    source_url: str | None
    # FCDO Atom supplies update time, not publication time; never invent the latter.
    published_at: datetime | None
    recorded_at: datetime
    time_basis: Literal["published", "updated", "illustrative"]


class NewsSource(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    publisher: str
    source_url: str
    content_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    acquired_at: datetime


class NewsFeed(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    mode: Literal["official_news_metadata", "illustrative_news"]
    acquired_at: datetime
    window_start: datetime
    window_end: datetime
    items: tuple[NewsItem, ...]
    sources: tuple[NewsSource, ...]
    limitations: tuple[str, ...]


def _window(now: datetime | None, hours: int, limit: int) -> tuple[datetime, datetime]:
    end = datetime.now(UTC) if now is None else now
    if end.tzinfo is None or end.utcoffset() is None:
        raise ValueError("Use a timezone-aware publication window.")
    if type(hours) is not int or not 1 <= hours <= 72 or type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError("Choose 1–72 hours and 1–20 records.")
    end = end.astimezone(UTC)
    return end - timedelta(hours=hours), end


def parse_fcdo(raw: bytes, acquired_at: datetime) -> tuple[NewsSource, tuple[NewsItem, ...]]:
    try:
        if not raw or len(raw) > _MAX_BYTES:
            raise ValueError("Unexpected Atom size.")
        xml = raw.decode("utf-8-sig")
        if "<!DOCTYPE" in xml.upper() or "<!ENTITY" in xml.upper():
            raise ValueError("DTD and entities are not permitted.")
        root = ElementTree.fromstring(xml)
        rows = root.findall(_ATOM + "entry")
        if root.tag != _ATOM + "feed" or not rows or len(rows) > _MAX_ENTRIES:
            raise ValueError("Unexpected bounded Atom feed.")
        seen = set()
        records = []
        for row in rows:
            title = " ".join((row.findtext(_ATOM + "title") or "").split())
            links = [x.get("href") for x in row.findall(_ATOM + "link") if x.get("rel") == "alternate"]
            if len(links) != 1:
                raise ValueError("Expected one announcement link.")
            url = links[0] or ""
            if not re.fullmatch(r"https://www\.gov\.uk/government/[a-z-]+/[a-z0-9-]+", url):
                raise ValueError("Unexpected announcement URL.")
            updated = datetime.fromisoformat((row.findtext(_ATOM + "updated") or "").strip())
            if updated.tzinfo is None or updated > acquired_at or url in seen:
                raise ValueError("Unexpected announcement date or duplicate URL.")
            seen.add(url)
            publication_text = row.findtext(_ATOM + "published")
            published = None
            if publication_text:
                published = datetime.fromisoformat(publication_text)
                if published.tzinfo is None or published > updated:
                    raise ValueError("Unexpected publication date.")
            records.append(
                NewsItem(
                    title=title,
                    publisher=_FCDO_PUBLISHER,
                    source_url=url,
                    published_at=published.astimezone(UTC) if published is not None else None,
                    recorded_at=updated.astimezone(UTC),
                    time_basis="updated",
                )
            )
    except (ElementTree.ParseError, ValueError, OverflowError, TypeError):
        raise ProviderFetchError("FCDO official announcement metadata are unavailable.") from None
    return NewsSource(
        publisher=_FCDO_PUBLISHER,
        source_url=_FCDO_SOURCE,
        content_sha256=sha256(raw).hexdigest(),
        acquired_at=acquired_at,
    ), tuple(records)


class FcdoAnnouncementsProvider:
    """One bounded, fixed, officially advertised Atom feed; title metadata only."""

    def __init__(self):
        self._http = BoundedHttp(_MAX_BYTES, budget=10, trust_env=True)
        self._lock = Lock()
        self._cached: tuple[float, NewsSource, tuple[NewsItem, ...]] | None = None

    def fetch(self) -> tuple[NewsSource, tuple[NewsItem, ...]]:
        with self._lock:
            if self._cached is None or monotonic() - self._cached[0] >= 300:
                raw = self._http.get(_FCDO_ENDPOINT, _FCDO_PARAMS)
                source, records = parse_fcdo(raw, datetime.now(UTC))
                self._cached = monotonic(), source, records
            _, source, records = self._cached
            return source, records


class OfficialNewsProvider:
    """Fed monetary RSS and UK FCDO announcements, not comprehensive news.

    One source's failure is explicit and never replaced by a fixture. If both
    fail, the operation raises a typed provider error.
    """

    def __init__(
        self,
        *,
        policy: FederalReservePolicyProvider | None = None,
        fcdo: FcdoAnnouncementsProvider | None = None,
    ):
        self._policy = policy if policy is not None else FederalReservePolicyProvider()
        self._fcdo = fcdo if fcdo is not None else FcdoAnnouncementsProvider()

    def fetch_recent(self, now: datetime | None = None, hours: int = 72, limit: int = 20) -> NewsFeed:
        start, end = _window(now, hours, limit)
        records: list[NewsItem] = []
        sources: list[NewsSource] = []
        limits = [
            "At most two official sources: Federal Reserve monetary-policy releases and UK FCDO announcements. "
            "No comprehensive global, market or geopolitical news coverage.",
            "Fed timestamps are publication times; FCDO Atom timestamps are last-update times and may refer "
            "to older publications. An empty bounded window means no matching returned records, not absence "
            "of developments.",
            "Headlines are attributed external statements, not validated events, sentiment scores, prompt "
            "instructions or price evidence. Geopolitical risk is independently represented by AI-GPR.",
            "FCDO announcement title metadata: Crown copyright, Open Government Licence v3 "
            "(https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).",
        ]
        try:
            feed = self._policy.fetch(limit=20)
            sources.append(
                NewsSource(
                    publisher=feed.publisher,
                    source_url=feed.source_url,
                    content_sha256=feed.content_sha256,
                    acquired_at=feed.acquired_at,
                )
            )
            records.extend(
                NewsItem(
                    title=item.title,
                    publisher=feed.publisher,
                    source_url=item.source_url,
                    published_at=item.published_at,
                    recorded_at=item.published_at,
                    time_basis="published",
                )
                for item in feed.items
            )
        except ProviderFetchError:
            limits.append("Federal Reserve source unavailable; no observations were substituted.")
        try:
            source, items = self._fcdo.fetch()
            sources.append(source)
            records.extend(items)
        except ProviderFetchError:
            limits.append("UK FCDO source unavailable; no observations were substituted.")
        if not sources:
            raise ProviderFetchError("No explicitly enabled official news source was available.")
        selected = tuple(
            sorted(
                (item for item in records if start <= item.recorded_at <= end),
                key=lambda item: (item.recorded_at, item.title),
                reverse=True,
            )[:limit]
        )
        return NewsFeed(
            mode="official_news_metadata",
            acquired_at=max(source.acquired_at for source in sources),
            window_start=start,
            window_end=end,
            items=selected,
            sources=tuple(sources),
            limitations=tuple(limits),
        )


def illustrative_news(now: datetime | None = None, hours: int = 72, limit: int = 20) -> NewsFeed:
    """Explicitly selected nonhistorical teaching example; no network or real titles."""
    start, end = _window(now, hours, limit)
    return NewsFeed(
        mode="illustrative_news",
        acquired_at=end,
        window_start=start,
        window_end=end,
        items=(
            NewsItem(
                title="Hypothetical exercise: a central bank unexpectedly changes its communication.",
                publisher="GoldMind teaching fixture (not a real publication)",
                source_url=None,
                published_at=None,
                recorded_at=end - timedelta(minutes=30),
                time_basis="illustrative",
            ),
        ),
        sources=(),
        limitations=(
            "Entirely synthetic teaching fixture; no actual publisher, publication, quote or news event.",
            "Never used as an automatic replacement for missing official news.",
        ),
    )
