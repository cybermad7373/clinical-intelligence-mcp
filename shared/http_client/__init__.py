"""Async HTTP client ports shared by CIP MCP servers.

Interface-level placeholders for MCP-0.2 (M22). No network calls, vendor SDKs
or cloud integrations are implemented here.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable


class HttpMethod(StrEnum):
    """HTTP methods exposed to source adapters."""

    GET = "GET"
    POST = "POST"


@dataclass(frozen=True, slots=True)
class TimeoutPolicy:
    """Timeouts resolved from the source registry."""

    connect_seconds: float
    read_seconds: float
    write_seconds: float
    pool_seconds: float


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    """Retry rules from docs/09: jittered 429/5xx retries, at most three attempts."""

    max_attempts: int = 3
    backoff_seconds: float = 0.5
    jitter: bool = True
    honour_retry_after: bool = True


@runtime_checkable
class HttpResponse(Protocol):
    """Minimal response surface an adapter needs."""

    @property
    def status_code(self) -> int: ...

    @property
    def headers(self) -> Mapping[str, str]: ...

    @property
    def content(self) -> bytes: ...

    def json(self) -> Any: ...


@runtime_checkable
class HttpClient(Protocol):
    """Async client bound to one source, its registry policy and egress allow-list."""

    async def request(
        self,
        method: HttpMethod,
        url: str,
        *,
        params: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        json_body: Any | None = None,
    ) -> HttpResponse: ...

    async def get(
        self,
        url: str,
        *,
        params: Mapping[str, Any] | None = None,
    ) -> HttpResponse: ...

    async def aclose(self) -> None: ...


@runtime_checkable
class HttpClientFactory(Protocol):
    """Creates clients whose UA, timeouts, retries and allow-list come from the registry."""

    def for_source(self, source_id: str) -> HttpClient: ...


@runtime_checkable
class EgressAllowList(Protocol):
    """Only registry ``base_url`` hosts may be called."""

    def is_allowed(self, url: str) -> bool: ...
