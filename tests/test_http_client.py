"""Offline tests for the MCP-1.2 shared HTTP client.

No test makes a network call: every request goes through ``httpx.MockTransport``
and retries use an injected sleep.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import httpx
import pytest

from shared.http_client import (
    BreakerPolicy,
    CircuitBreakerRegistry,
    HostAllowList,
    HttpClient,
    HttpConfigurationError,
    HttpError,
    HttpMethod,
    HttpxHttpClient,
    RetryPolicy,
    SourceHttpPolicy,
    TimeoutPolicy,
    build_user_agent,
    parse_retry_after,
    to_httpx_timeout,
)
from shared.http_client.errors import redact_url

BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
HOST = "eutils.ncbi.nlm.nih.gov"
CONTACT = "test@example.invalid"
VERSION = "9.9.9"
Handler = Callable[[httpx.Request], httpx.Response]
Sleep = Callable[[float], Awaitable[None]]


def _run(coro):  # type: ignore[no-untyped-def]
    return asyncio.run(coro)


def _client(
    handler: Handler,
    *,
    retry: RetryPolicy | None = None,
    breaker: CircuitBreakerRegistry | None = None,
    delays: list[float] | None = None,
    random_fn: Callable[[], float] | None = None,
    sleep: Sleep | None = None,
) -> HttpxHttpClient:
    recorded = delays if delays is not None else []

    async def fake_sleep(seconds: float) -> None:
        recorded.append(seconds)

    return HttpxHttpClient(
        policy=SourceHttpPolicy(
            source_id="eutils",
            base_url=BASE,
            retry=retry or RetryPolicy(),
        ),
        contact_email=CONTACT,
        allow_list=HostAllowList([BASE]),
        breaker=breaker or CircuitBreakerRegistry(),
        version=VERSION,
        transport=httpx.MockTransport(handler),
        sleep=sleep or fake_sleep,
        random_fn=random_fn or (lambda: 0.5),
    )


def _sequence(*responses: httpx.Response) -> tuple[Handler, list[httpx.Request]]:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        index = min(len(requests) - 1, len(responses) - 1)
        return responses[index]

    return handler, requests


def test_user_agent_contains_version_and_contact() -> None:
    handler, requests = _sequence(httpx.Response(200))
    client = _client(handler)
    _run(client.get("esearch.fcgi"))

    assert build_user_agent(CONTACT, VERSION) == f"CIP/{VERSION} (mailto:{CONTACT})"
    assert requests[0].headers["User-Agent"] == f"CIP/{VERSION} (mailto:{CONTACT})"


def test_missing_contact_fails_fast() -> None:
    with pytest.raises(HttpConfigurationError):
        build_user_agent("")


def test_contact_with_newline_is_rejected() -> None:
    with pytest.raises(HttpConfigurationError):
        build_user_agent("test@example.invalid\r\nX-Injected: yes")


@pytest.mark.parametrize(
    "contact",
    [
        "@",
        "a@b@c",
        "a@b",
        "a@-example.invalid",
        "a@example..invalid",
        ".a@example.invalid",
        "a.@example.invalid",
        "a b@example.invalid",
        "a@example.invalid\x00",
    ],
)
def test_invalid_contact_emails_are_rejected(contact: str) -> None:
    with pytest.raises(HttpConfigurationError):
        build_user_agent(contact)


def test_timeout_policy_maps_to_httpx_timeout() -> None:
    timeout = to_httpx_timeout(TimeoutPolicy(1.0, 2.0, 3.0, 4.0))

    assert timeout.connect == 1.0
    assert timeout.read == 2.0
    assert timeout.write == 3.0
    assert timeout.pool == 4.0


def test_get_joins_relative_path_to_base_url() -> None:
    handler, requests = _sequence(httpx.Response(200))
    client = _client(handler)

    _run(client.get("esearch.fcgi", params={"db": "pubmed"}))

    url = requests[0].url
    assert str(url).startswith(f"{BASE}/esearch.fcgi")
    assert url.params["db"] == "pubmed"


def test_params_and_headers_are_forwarded() -> None:
    handler, requests = _sequence(httpx.Response(200))
    client = _client(handler)

    async def call() -> None:
        await client.request(
            HttpMethod.GET,
            "esummary.fcgi",
            params={"id": "123"},
            headers={"Accept": "application/json"},
        )

    _run(call())

    assert requests[0].url.params["id"] == "123"
    assert requests[0].headers["Accept"] == "application/json"


def test_caller_cannot_override_user_agent() -> None:
    handler, requests = _sequence(httpx.Response(200))
    client = _client(handler)

    async def call() -> None:
        await client.request(
            HttpMethod.GET,
            "esearch.fcgi",
            headers={"user-agent": "not-cip"},
        )

    _run(call())

    assert requests[0].headers["User-Agent"].startswith("CIP/")


def test_retries_500_then_succeeds() -> None:
    delays: list[float] = []
    handler, requests = _sequence(httpx.Response(500), httpx.Response(200))
    client = _client(handler, delays=delays)

    response = _run(client.get("esearch.fcgi"))

    assert response.status_code == 200
    assert len(requests) == 2
    assert len(delays) == 1


def test_retries_429_and_honours_retry_after() -> None:
    delays: list[float] = []
    handler, requests = _sequence(
        httpx.Response(429, headers={"Retry-After": "2"}),
        httpx.Response(200),
    )
    client = _client(handler, delays=delays)

    response = _run(client.get("esearch.fcgi"))

    assert response.status_code == 200
    assert len(requests) == 2
    assert delays == [2.0]


def test_retry_after_http_date_is_parsed() -> None:
    now = datetime(2026, 12, 11, 12, 0, 0, tzinfo=UTC)

    delay = parse_retry_after("Fri, 11 Dec 2026 12:00:10 GMT", now=now)

    assert delay == pytest.approx(10.0)


def test_gives_up_after_max_attempts() -> None:
    delays: list[float] = []
    handler, requests = _sequence(httpx.Response(503))
    client = _client(handler, delays=delays)

    with pytest.raises(HttpError) as error:
        _run(client.get("esearch.fcgi"))

    assert error.value.kind == "SourceUnavailable"
    assert error.value.status_code == 503
    assert len(requests) == 3
    assert len(delays) == 2


def test_does_not_retry_400() -> None:
    handler, requests = _sequence(httpx.Response(400))
    client = _client(handler)

    with pytest.raises(HttpError) as error:
        _run(client.get("esearch.fcgi"))

    assert error.value.kind == "InvalidInput"
    assert len(requests) == 1


def test_408_maps_to_source_unavailable_after_retries() -> None:
    handler, requests = _sequence(httpx.Response(408))
    client = _client(handler, retry=RetryPolicy(max_attempts=1))

    with pytest.raises(HttpError) as error:
        _run(client.get("esearch.fcgi"))

    assert error.value.kind == "SourceUnavailable"
    assert error.value.status_code == 408
    assert len(requests) == 1


@pytest.mark.parametrize(
    ("status_code", "kind"),
    [
        (401, "Unauthorized"),
        (403, "Unauthorized"),
        (404, "NotFound"),
        (451, "TermsViolation"),
        (302, "SourceUnavailable"),
    ],
)
def test_maps_non_retryable_statuses(status_code: int, kind: str) -> None:
    handler, requests = _sequence(httpx.Response(status_code))
    client = _client(handler)

    with pytest.raises(HttpError) as error:
        _run(client.get("esearch.fcgi"))

    assert error.value.kind == kind
    assert len(requests) == 1


def test_transport_error_is_retried_then_mapped() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        raise httpx.ConnectError("offline", request=request)

    client = _client(handler)

    with pytest.raises(HttpError) as error:
        _run(client.get("esearch.fcgi"))

    assert error.value.kind == "SourceUnavailable"
    assert len(requests) == 3


def test_egress_allow_list_blocks_unknown_host() -> None:
    handler, requests = _sequence(httpx.Response(200))
    client = _client(handler)

    with pytest.raises(HttpConfigurationError):
        _run(client.get("https://not-registered.example.invalid/data"))

    assert requests == []


def test_http_scheme_is_rejected() -> None:
    handler, requests = _sequence(httpx.Response(200))
    client = _client(handler)

    with pytest.raises(HttpConfigurationError):
        _run(client.get("http://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"))

    assert requests == []


def test_api_key_is_redacted_from_error_message() -> None:
    handler, _requests = _sequence(httpx.Response(500))
    client = _client(handler)

    with pytest.raises(HttpError) as error:
        _run(client.get("esearch.fcgi", params={"api_key": "secret-value"}))

    message = str(error.value)
    assert "secret-value" not in message
    assert "api_key" not in message
    assert BASE.split("//")[1] in message


def test_redact_url_drops_userinfo_query_and_fragment() -> None:
    redacted = redact_url(
        "https://apikey:supersecret@eutils.ncbi.nlm.nih.gov/entrez/eutils/"
        "esearch.fcgi?api_key=secret#fragment"
    )

    assert redacted == (
        "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    )
    assert "apikey" not in redacted
    assert "supersecret" not in redacted
    assert "secret" not in redacted


def test_redact_url_falls_back_for_invalid_url() -> None:
    assert redact_url("not a url") == "<redacted-url>"


def test_redact_url_drops_malformed_netloc_credentials() -> None:
    redacted = redact_url("https://user:pass/host.example/x")

    assert redacted == "https://user/host.example/x"
    assert "pass" not in redacted


def test_redact_url_drops_invalid_port_without_echoing_it() -> None:
    redacted = redact_url("https://user:pass@host.example:secret/x")

    assert redacted == "https://host.example/x"
    assert "pass" not in redacted
    assert "secret" not in redacted


def test_redact_url_preserves_valid_port_and_ipv6() -> None:
    assert redact_url("https://host.example:8443/x?q=1") == (
        "https://host.example:8443/x"
    )
    assert redact_url("https://[::1]:8443/x") == "https://[::1]:8443/x"


def test_userinfo_url_is_blocked_without_contacting_transport() -> None:
    handler, requests = _sequence(httpx.Response(200))
    client = _client(handler)

    with pytest.raises(HttpConfigurationError) as error:
        _run(
            client.get(
                "https://apikey:supersecret@eutils.ncbi.nlm.nih.gov/entrez/"
                "eutils/esearch.fcgi"
            )
        )

    assert requests == []
    assert "supersecret" not in str(error.value)


def test_malformed_port_is_rejected_as_invalid_input() -> None:
    handler, requests = _sequence(httpx.Response(200))
    client = _client(handler)

    with pytest.raises(HttpConfigurationError) as error:
        _run(client.get("https://eutils.ncbi.nlm.nih.gov:99999/esearch.fcgi"))

    assert error.value.kind == "InvalidInput"
    assert requests == []


class _InvalidUrlTransport(httpx.AsyncBaseTransport):
    async def handle_async_request(
        self, request: httpx.Request
    ) -> httpx.Response:
        raise httpx.InvalidURL("invalid url")


def test_invalid_url_exception_maps_to_invalid_input() -> None:
    client = HttpxHttpClient(
        policy=SourceHttpPolicy("eutils", BASE, retry=RetryPolicy(max_attempts=1)),
        contact_email=CONTACT,
        allow_list=HostAllowList([BASE]),
        breaker=CircuitBreakerRegistry(),
        version=VERSION,
        transport=_InvalidUrlTransport(),
    )

    with pytest.raises(HttpConfigurationError) as error:
        _run(client.get("esearch.fcgi"))

    assert error.value.kind == "InvalidInput"


def test_registry_client_disables_environment_trust() -> None:
    handler, _requests = _sequence(httpx.Response(200))
    client = _client(handler)

    assert client._client.trust_env is False


def test_cancelled_half_open_probe_releases_slot_and_recovers() -> None:
    clock = [0.0]
    breaker = CircuitBreakerRegistry(
        BreakerPolicy(failure_threshold=1, reset_after_seconds=30),
        clock=lambda: clock[0],
    )
    breaker.record_failure(HOST)
    clock[0] = 30.0

    async def cancelling_sleep(seconds: float) -> None:
        raise asyncio.CancelledError

    handler, requests = _sequence(httpx.Response(503), httpx.Response(200))
    client = _client(
        handler,
        retry=RetryPolicy(max_attempts=2),
        breaker=breaker,
        sleep=cancelling_sleep,
    )

    with pytest.raises(asyncio.CancelledError):
        _run(client.get("esearch.fcgi"))
    assert len(requests) == 1

    response = _run(client.get("esearch.fcgi"))

    assert response.status_code == 200
    assert len(requests) == 2


def test_unexpected_exception_releases_half_open_slot() -> None:
    clock = [0.0]
    breaker = CircuitBreakerRegistry(
        BreakerPolicy(failure_threshold=1, reset_after_seconds=30),
        clock=lambda: clock[0],
    )
    breaker.record_failure(HOST)
    clock[0] = 30.0
    calls = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("boom")
        return httpx.Response(200)

    client = _client(
        handler,
        retry=RetryPolicy(max_attempts=1),
        breaker=breaker,
    )

    with pytest.raises(RuntimeError):
        _run(client.get("esearch.fcgi"))

    response = _run(client.get("esearch.fcgi"))

    assert response.status_code == 200


def test_response_json_is_available() -> None:
    handler, _requests = _sequence(httpx.Response(200, json={"count": 1}))
    client = _client(handler)

    response = _run(client.get("esearch.fcgi"))

    assert response.json() == {"count": 1}


def test_aclose_is_idempotent() -> None:
    handler, _requests = _sequence(httpx.Response(200))
    client = _client(handler)

    _run(client.aclose())
    _run(client.aclose())


def test_client_satisfies_http_client_protocol() -> None:
    handler, _requests = _sequence(httpx.Response(200))
    client = _client(handler)

    assert isinstance(client, HttpClient)


def test_post_is_not_retried_by_default() -> None:
    handler, requests = _sequence(httpx.Response(503))
    client = _client(handler)

    with pytest.raises(HttpError):
        _run(client.request(HttpMethod.POST, "esearch.fcgi"))

    assert len(requests) == 1


def test_post_can_retry_when_policy_allows() -> None:
    handler, requests = _sequence(httpx.Response(503), httpx.Response(200))
    client = _client(handler, retry=RetryPolicy(max_attempts=3, retry_post=True))

    response = _run(client.request(HttpMethod.POST, "esearch.fcgi"))

    assert response.status_code == 200
    assert len(requests) == 2


def test_open_breaker_fails_fast_without_transport_call() -> None:
    clock = [0.0]
    breaker = CircuitBreakerRegistry(
        BreakerPolicy(failure_threshold=2, reset_after_seconds=30),
        clock=lambda: clock[0],
    )
    handler, requests = _sequence(httpx.Response(503))
    client = _client(
        handler,
        retry=RetryPolicy(max_attempts=1),
        breaker=breaker,
    )

    for _ in range(2):
        with pytest.raises(HttpError):
            _run(client.get("esearch.fcgi"))

    with pytest.raises(HttpError) as error:
        _run(client.get("esearch.fcgi"))

    assert error.value.kind == "SourceUnavailable"
    assert error.value.retry_after is not None
    assert len(requests) == 2


def test_429_does_not_trip_breaker() -> None:
    clock = [0.0]
    breaker = CircuitBreakerRegistry(
        BreakerPolicy(failure_threshold=1, reset_after_seconds=30),
        clock=lambda: clock[0],
    )
    handler, requests = _sequence(httpx.Response(429))
    client = _client(
        handler,
        retry=RetryPolicy(max_attempts=1),
        breaker=breaker,
    )

    for _ in range(2):
        with pytest.raises(HttpError) as error:
            _run(client.get("esearch.fcgi"))
        assert error.value.kind == "RateLimited"

    assert len(requests) == 2
