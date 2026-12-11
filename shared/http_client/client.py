"""Async httpx implementation of the shared HTTP client (MCP-1.2)."""

from __future__ import annotations

import asyncio
import random as _random
from collections.abc import Awaitable, Callable, Mapping
from typing import Any
from urllib.parse import urlsplit

import httpx

from shared.http_client import HttpMethod, HttpResponse
from shared.http_client.breaker import CircuitBreakerRegistry
from shared.http_client.errors import (
    ErrorKind,
    HttpConfigurationError,
    HttpError,
    redact_url,
)
from shared.http_client.policy import (
    MAX_RETRY_DELAY_SECONDS,
    SourceHttpPolicy,
    build_user_agent,
    host_from_url,
    parse_retry_after,
    to_httpx_timeout,
)

SleepFn = Callable[[float], Awaitable[None]]
RandomFn = Callable[[], float]

RETRYABLE_STATUSES = frozenset({408, 429, 500, 502, 503, 504})


def _is_retryable_status(status_code: int) -> bool:
    return status_code in RETRYABLE_STATUSES or 500 <= status_code <= 599


def _error_kind(status_code: int) -> ErrorKind:
    if status_code == 429:
        return "RateLimited"
    if status_code == 408:
        return "SourceUnavailable"
    if status_code in (401, 403):
        return "Unauthorized"
    if status_code == 404:
        return "NotFound"
    if status_code == 451:
        return "TermsViolation"
    if 400 <= status_code < 500:
        return "InvalidInput"
    return "SourceUnavailable"


class HostAllowList:
    """Only HTTPS host/port pairs derived from registry ``base_url`` values may be called."""

    def __init__(self, base_urls: Mapping[str, str] | list[str] | tuple[str, ...]) -> None:
        values = base_urls.values() if isinstance(base_urls, Mapping) else base_urls
        entries: set[tuple[str, int]] = set()
        for url in values:
            try:
                parts = urlsplit(url)
                hostname = parts.hostname
                port = parts.port
            except ValueError:
                raise HttpConfigurationError(
                    f"invalid egress allow-list entry: {redact_url(url)}"
                ) from None
            if parts.scheme != "https" or not hostname:
                raise HttpConfigurationError(
                    f"egress allow-list entry must be an HTTPS URL: {redact_url(url)}"
                )
            if parts.username is not None or parts.password is not None:
                raise HttpConfigurationError(
                    "egress allow-list entries must not contain credentials"
                )
            if port == 0:
                raise HttpConfigurationError(
                    "egress allow-list entries must use a valid port"
                )
            entries.add((hostname.lower(), port if port is not None else 443))
        if not entries:
            raise HttpConfigurationError("egress allow-list requires at least one host")
        self._entries = frozenset(entries)

    @property
    def hosts(self) -> frozenset[str]:
        return frozenset(host for host, _port in self._entries)

    def is_allowed(self, url: str) -> bool:
        try:
            parts = urlsplit(url)
            hostname = parts.hostname
            port = parts.port
        except ValueError:
            return False
        if parts.scheme != "https" or not hostname:
            return False
        if parts.username is not None or parts.password is not None:
            return False
        return (hostname.lower(), port if port is not None else 443) in self._entries


class HttpxHttpClient:
    """One source-bound async client with retries, breaker and allow-list."""

    def __init__(
        self,
        *,
        policy: SourceHttpPolicy,
        contact_email: str,
        allow_list: HostAllowList,
        breaker: CircuitBreakerRegistry,
        version: str | None = None,
        client: httpx.AsyncClient | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        sleep: SleepFn | None = None,
        random_fn: RandomFn | None = None,
    ) -> None:
        self._policy = policy
        self._allow_list = allow_list
        self._breaker = breaker
        self._user_agent = build_user_agent(contact_email, version)
        self._sleep: SleepFn = sleep or asyncio.sleep
        self._random: RandomFn = random_fn or _random.random
        self._closed = False

        if client is not None and transport is not None:
            raise HttpConfigurationError("pass either client or transport, not both")
        self._client = client or httpx.AsyncClient(
            timeout=to_httpx_timeout(policy.timeout),
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        )

    @property
    def policy(self) -> SourceHttpPolicy:
        return self._policy

    @property
    def user_agent(self) -> str:
        return self._user_agent

    async def request(
        self,
        method: HttpMethod,
        url: str,
        *,
        params: Mapping[str, Any] | None = None,
        headers: Mapping[str, str] | None = None,
        json_body: Any | None = None,
    ) -> HttpResponse:
        target = self._resolve_url(url)
        if not self._allow_list.is_allowed(target):
            raise HttpConfigurationError(
                f"blocked by egress allow-list: {redact_url(target)}"
            )

        host = host_from_url(target)
        lease = self._breaker.before_request(host)
        try:
            return await self._send(
                method,
                host,
                target,
                params=params,
                headers=headers,
                json_body=json_body,
            )
        finally:
            # Release a half-open probe slot even on cancellation or an
            # unexpected exception, otherwise the breaker could wedge forever.
            self._breaker.release(lease)

    async def _send(
        self,
        method: HttpMethod,
        host: str,
        target: str,
        *,
        params: Mapping[str, Any] | None,
        headers: Mapping[str, str] | None,
        json_body: Any | None,
    ) -> HttpResponse:
        request_headers = {
            key: value
            for key, value in (headers or {}).items()
            if key.lower() != "user-agent"
        }
        request_headers["User-Agent"] = self._user_agent
        method_value = method.value if isinstance(method, HttpMethod) else str(method)
        retry_method = method == HttpMethod.GET or (
            method == HttpMethod.POST and self._policy.retry.retry_post
        )

        attempt = 1
        while True:
            try:
                response = await self._client.request(
                    method_value,
                    target,
                    params=params,
                    headers=request_headers,
                    json=json_body,
                )
            except httpx.InvalidURL:
                # Raised before a request is sent; the caller supplied a
                # syntactically invalid URL, so this is an input error.
                raise HttpConfigurationError(
                    f"invalid URL requested: {redact_url(target)}"
                ) from None
            except httpx.TimeoutException:
                if retry_method and attempt < self._policy.retry.max_attempts:
                    await self._wait_before_retry(attempt, None)
                    attempt += 1
                    continue
                self._breaker.record_failure(host)
                raise HttpError(
                    "SourceUnavailable",
                    f"timeout requesting {redact_url(target)}",
                ) from None
            except httpx.HTTPError as exc:
                if retry_method and attempt < self._policy.retry.max_attempts:
                    await self._wait_before_retry(attempt, None)
                    attempt += 1
                    continue
                self._breaker.record_failure(host)
                raise HttpError(
                    "SourceUnavailable",
                    f"transport failure ({type(exc).__name__}) requesting "
                    f"{redact_url(target)}",
                ) from None

            status_code = response.status_code
            retry_after = parse_retry_after(response.headers.get("Retry-After"))

            if 200 <= status_code < 300:
                self._breaker.record_success(host)
                return response

            if _is_retryable_status(status_code):
                if retry_method and attempt < self._policy.retry.max_attempts:
                    await self._wait_before_retry(attempt, retry_after)
                    attempt += 1
                    continue

                if status_code == 429:
                    # The host answered, so it is not an outage; the caller retries later.
                    self._breaker.record_success(host)
                else:
                    self._breaker.record_failure(host)
                raise HttpError(
                    _error_kind(status_code),
                    f"HTTP {status_code} from {redact_url(target)}",
                    status_code=status_code,
                    retry_after=retry_after,
                )

            self._breaker.record_success(host)
            raise HttpError(
                _error_kind(status_code),
                f"HTTP {status_code} from {redact_url(target)}",
                status_code=status_code,
                retry_after=retry_after,
            )

    async def get(
        self,
        url: str,
        *,
        params: Mapping[str, Any] | None = None,
    ) -> HttpResponse:
        return await self.request(HttpMethod.GET, url, params=params)

    async def aclose(self) -> None:
        if self._closed:
            return
        self._closed = True
        await self._client.aclose()

    def _resolve_url(self, url: str) -> str:
        try:
            parts = urlsplit(url)
        except ValueError as exc:
            raise HttpConfigurationError("invalid request URL") from exc
        if parts.scheme and parts.netloc:
            return url
        return f"{self._policy.base_url.rstrip('/')}/{url.lstrip('/')}"

    async def _wait_before_retry(self, attempt: int, retry_after: float | None) -> None:
        if retry_after is not None and self._policy.retry.honour_retry_after:
            delay = retry_after
        else:
            delay = self._policy.retry.backoff_seconds * (2 ** (attempt - 1))
            if self._policy.retry.jitter:
                delay *= 0.5 + 0.5 * self._random()

        await self._sleep(min(max(delay, 0.0), MAX_RETRY_DELAY_SECONDS))


__all__ = ["HostAllowList", "HttpxHttpClient", "RETRYABLE_STATUSES", "SleepFn"]
