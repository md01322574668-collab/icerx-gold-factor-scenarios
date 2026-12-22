"""World Bank monthly XLSX provider; standard domain, no tokens or market-data signup."""

from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit

from .gold_factor_scenarios import KNOWN, PORTAL, links, parse_prices
from .gold_models import Dataset, Source
from .source_fetch import retrieve


class DataUnavailable(RuntimeError):
    """Raised when an upstream or cache dataset cannot safely be used."""


class Provider(Protocol):
    def fetch(self) -> Dataset: ...


class WorldBankProvider:
    @staticmethod
    def _parse(data: bytes, source: Source) -> Dataset:
        prices = parse_prices(data)
        if not prices:
            raise ValueError("Workbook has no supported monthly observations")
        source = source.model_copy(update={"latest_observation": max(prices)})
        return Dataset(prices=prices, source=source)

    def local(self, path: str | Path) -> Dataset:
        try:
            data, _ = retrieve(KNOWN, str(path))
            return self._parse(
                data,
                Source(
                    mode="local-workbook",
                    source_url=None,
                    workbook_sha256=sha256(data).hexdigest(),
                    latest_observation="0001-01",
                    note="Unverified local workbook; the service cannot attest its origin",
                ),
            )
        except Exception as exc:
            raise DataUnavailable("Could not read the provided World Bank workbook") from exc

    def fetch(self) -> Dataset:
        try:
            page, _ = retrieve(PORTAL, timeout=12, allowed_hosts={"www.worldbank.org"})
            candidates = links(page.decode("utf-8"))
        except (OSError, ValueError):
            candidates = []
        failures: list[str] = []
        for url in dict.fromkeys([*candidates[:3], KNOWN]):
            try:
                data, meta = retrieve(url, timeout=20, allowed_hosts={"thedocs.worldbank.org"})
                final = urlsplit(meta["source_url"])
                if final.scheme != "https" or final.hostname != "thedocs.worldbank.org":
                    raise ValueError("Workbook redirected outside World Bank")
                source = Source(
                    mode="live",
                    source_url=meta["source_url"],
                    downloaded_at=datetime.now(UTC),
                    last_modified=meta.get("last_modified"),
                    workbook_sha256=sha256(data).hexdigest(),
                    latest_observation="0001-01",
                    note=None
                    if url in candidates
                    else "Pinned official edition; check the latest observation month",
                )
                return self._parse(data, source)
            except Exception as exc:
                failures.append(type(exc).__name__)
        raise DataUnavailable(f"World Bank workbook unavailable or invalid ({', '.join(failures)})")
