"""Bounded HTTP reads for trusted, fixed-endpoint provider adapters."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Iterable

import httpx

from ..domain.exceptions import ProviderFetchError, RateLimitError

_RETRYABLE = {429, 500, 502, 503, 504}
_ERRORS = (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError)


def _check(status: int) -> None:
    if status == 429:
        raise RateLimitError("Historical observations provider is rate limited.")
    if status != 200:
        raise ProviderFetchError("Historical observations provider returned an unsuccessful response.")


class BoundedHttp:
    """Two attempts at most, no redirects, no credential-bearing errors."""

    def __init__(self, max_bytes: int, *, budget: float = 6.0, pause: float = 0.1, trust_env: bool = False):
        self.max_bytes = max_bytes
        self.budget = budget
        self.pause = pause
        self.trust_env = trust_env

    @staticmethod
    def _time_left(deadline: float) -> float:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ProviderFetchError("Historical observations provider exceeded its time budget.")
        return remaining

    def _receive(self, buf: bytearray, chunk: bytes, deadline: float) -> None:
        self._time_left(deadline)
        if len(buf) + len(chunk) > self.max_bytes:
            raise ProviderFetchError("Historical observations response exceeded its size limit.")
        buf.extend(chunk)

    def _collect(self, chunks: Iterable[bytes], deadline: float) -> bytes:
        buf = bytearray()
        for chunk in chunks:
            self._receive(buf, chunk, deadline)
        return bytes(buf)

    def get(self, endpoint: str, params: dict[str, str]) -> bytes:
        deadline = time.monotonic() + self.budget
        try:
            with httpx.Client(follow_redirects=False, trust_env=self.trust_env) as client:
                for attempt in range(2):
                    try:
                        with client.stream(
                            "GET",
                            endpoint,
                            params=params,
                            headers={"Accept-Encoding": "identity"},
                            timeout=min(self._time_left(deadline), self.budget / 2),
                        ) as reply:
                            if attempt or reply.status_code not in _RETRYABLE:
                                _check(reply.status_code)
                                if reply.headers.get("content-encoding", "identity").lower() != "identity":
                                    raise ProviderFetchError("Unexpected response content encoding.")
                                return self._collect(reply.iter_raw(), deadline)
                    except _ERRORS:
                        if attempt:
                            raise
                    time.sleep(min(self.pause, self._time_left(deadline)))
        except (httpx.HTTPError, ImportError):
            raise ProviderFetchError("Historical observations provider is unavailable.") from None
        raise ProviderFetchError("Historical observations provider is unavailable.")

    async def get_async(self, endpoint: str, params: dict[str, str]) -> bytes:
        deadline = time.monotonic() + self.budget
        try:
            async with (
                asyncio.timeout(self.budget),
                httpx.AsyncClient(follow_redirects=False, trust_env=self.trust_env) as client,
            ):
                for attempt in range(2):
                    try:
                        async with client.stream(
                            "GET",
                            endpoint,
                            params=params,
                            headers={"Accept-Encoding": "identity"},
                            timeout=min(self._time_left(deadline), self.budget / 2),
                        ) as reply:
                            if attempt or reply.status_code not in _RETRYABLE:
                                _check(reply.status_code)
                                if reply.headers.get("content-encoding", "identity").lower() != "identity":
                                    raise ProviderFetchError("Unexpected response content encoding.")
                                buf = bytearray()
                                async for chunk in reply.aiter_raw():
                                    self._receive(buf, chunk, deadline)
                                return bytes(buf)
                    except _ERRORS:
                        if attempt:
                            raise
                    await asyncio.sleep(min(self.pause, self._time_left(deadline)))
        except (TimeoutError, httpx.HTTPError, ImportError):
            raise ProviderFetchError("Historical observations provider is unavailable.") from None
        raise ProviderFetchError("Historical observations provider is unavailable.")
