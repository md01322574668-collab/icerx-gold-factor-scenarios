"""Explicitly selected official Federal Reserve monetary-policy press release metadata."""

from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from hashlib import sha256
from re import fullmatch
from threading import Lock
from time import monotonic
from xml.etree import ElementTree

from ..domain.exceptions import ProviderFetchError
from ..domain.models import PolicyEvent, PolicyFeed
from ..infrastructure.http import BoundedHttp

SOURCE_URL = "https://www.federalreserve.gov/feeds/press_monetary.xml"
_MAX_BYTES = 256 * 1024
_MAX_ITEMS = 200
_MAX_RESULTS = 20


def parse_feed(raw: bytes, acquired_at: datetime) -> PolicyFeed:
    try:
        if not raw or len(raw) > _MAX_BYTES:
            raise ValueError("Unexpected feed size.")
        xml = raw.decode("utf-8-sig")
        if "<!DOCTYPE" in xml.upper() or "<!ENTITY" in xml.upper():
            raise ValueError("DTD and entity declarations are not permitted.")
        root = ElementTree.fromstring(xml)
        if root.tag != "rss" or root.attrib.get("version") != "2.0":
            raise ValueError("Unexpected feed format.")
        feed = root.findall("./channel/item")
        if not feed or len(feed) > _MAX_ITEMS:
            raise ValueError("No bounded set of publication records.")
        items = []
        seen: set[str] = set()
        for record in feed:
            url = (record.findtext("link") or "").strip()
            title = " ".join((record.findtext("title") or "").split())
            when = parsedate_to_datetime((record.findtext("pubDate") or "").strip())
            if (
                not fullmatch(
                    r"https://www\.federalreserve\.gov/newsevents/pressreleases/monetary[0-9]{8}[a-z]?\.htm",
                    url,
                )
                or when.tzinfo is None
                or when > acquired_at
                or not title
                or url in seen
            ):
                raise ValueError("Unexpected publication metadata.")
            seen.add(url)
            items.append(PolicyEvent(title=title, source_url=url, published_at=when.astimezone(UTC)))
    except (ElementTree.ParseError, ValueError, OverflowError, TypeError):
        raise ProviderFetchError("Official Federal Reserve release metadata is unavailable.") from None
    return PolicyFeed(
        source_url=SOURCE_URL,
        acquired_at=acquired_at,
        content_sha256=sha256(raw).hexdigest(),
        items=tuple(sorted(items, key=lambda item: item.published_at, reverse=True)[:_MAX_RESULTS]),
    )


class FederalReservePolicyProvider:
    """Single-process fresh-only cache; operator still has to enable network use."""

    def __init__(self):
        self._http = BoundedHttp(_MAX_BYTES, budget=10.0, trust_env=True)
        self._lock = Lock()
        self._value: tuple[float, PolicyFeed] | None = None

    def fetch(self, limit: int = 10) -> PolicyFeed:
        if type(limit) is not int or not 1 <= limit <= _MAX_RESULTS:
            raise ValueError("Choose 1–20 items.")
        with self._lock:
            if self._value is None or monotonic() - self._value[0] >= 300:
                raw = self._http.get(SOURCE_URL, {})
                self._value = monotonic(), parse_feed(raw, datetime.now(UTC))
            feed = self._value[1]
        return feed.model_copy(update={"items": feed.items[:limit]})
