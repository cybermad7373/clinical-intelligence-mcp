"""Async HTTP client shared by CIP MCP servers (MCP-1.2).

The ports below were introduced by MCP-0.2 (M22). MCP-1.2 adds a concrete async
``httpx`` implementation with a contact User-Agent, registry timeouts and
retries, a per-host circuit breaker and an HTTPS egress allow-list.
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
    """Retry rules: jittered 408/429/5xx retries, at most three attempts."""

    max_attempts: int = 3
    backoff_seconds: float = 0.5
    jitter: bool = True
    honour_retry_after: bool = True
    retry_post: bool = False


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


from shared.http_client.breaker import (  # noqa: E402
    BreakerPolicy,
    CircuitBreakerRegistry,
    ProbeLease,
)
from shared.http_client.client import HostAllowList, HttpxHttpClient  # noqa: E402
from shared.http_client.errors import (  # noqa: E402
    ErrorKind,
    HttpConfigurationError,
    HttpError,
)
from shared.http_client.factory import RegistryHttpClientFactory  # noqa: E402
from shared.http_client.policy import (  # noqa: E402
    SourceHttpPolicy,
    build_user_agent,
    parse_retry_after,
    to_httpx_timeout,
)
from shared.http_client.registry import load_source_policies  # noqa: E402

__all__ = [
    "BreakerPolicy",
    "CircuitBreakerRegistry",
    "EgressAllowList",
    "ErrorKind",
    "HostAllowList",
    "HttpClient",
    "HttpClientFactory",
    "HttpConfigurationError",
    "HttpError",
    "HttpMethod",
    "HttpResponse",
    "HttpxHttpClient",
    "ProbeLease",
    "RegistryHttpClientFactory",
    "RetryPolicy",
    "SourceHttpPolicy",
    "TimeoutPolicy",
    "build_user_agent",
    "load_source_policies",
    "parse_retry_after",
    "to_httpx_timeout",
]
