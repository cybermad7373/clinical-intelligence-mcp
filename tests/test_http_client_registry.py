"""Offline tests for registry-backed HTTP policy, factory and allow-list."""

from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest

from shared.http_client import (
    HostAllowList,
    HttpConfigurationError,
    HttpError,
    RegistryHttpClientFactory,
    SourceHttpPolicy,
    load_source_policies,
)

BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
CONTACT = "test@example.invalid"

REGISTRY_TEMPLATE = """
sources:
  - id: {source_id}
    server: s02_literature
    base_url: {base_url}
    docs_url: https://example.invalid/docs
    auth: none
    what: test source
    probe: "GET {base_url}/probe"
    tier: T1
    route: live-api
    rate_limit: "3 req/s"
    cost: free
    status: {status}
    last_verified_at: null
"""


def _write_registry(
    tmp_path: Path,
    *,
    source_id: str = "test_source",
    base_url: str = BASE,
    status: str = "active",
    extra: str = "",
) -> Path:
    path = tmp_path / "sources.yaml"
    path.write_text(
        REGISTRY_TEMPLATE.format(
            source_id=source_id, base_url=base_url, status=status
        )
        + extra,
        encoding="utf-8",
    )
    return path


def test_loads_eutils_base_url_and_defaults() -> None:
    policies = load_source_policies()

    assert "eutils" in policies
    policy = policies["eutils"]
    assert policy.base_url == BASE
    assert policy.status == "pending"
    assert policy.timeout.connect_seconds == 5
    assert policy.retry.max_attempts == 3


def test_reads_optional_http_block(tmp_path: Path) -> None:
    extra = """    http:
      timeout:
        connect_seconds: 1
        read_seconds: 2
        write_seconds: 3
        pool_seconds: 4
      retry:
        max_attempts: 2
        backoff_seconds: 0.1
        jitter: false
        honour_retry_after: false
      breaker:
        failure_threshold: 7
        reset_after_seconds: 9
"""
    path = _write_registry(tmp_path, extra=extra)

    policy = load_source_policies(path)["test_source"]

    assert policy.timeout.connect_seconds == 1
    assert policy.timeout.read_seconds == 2
    assert policy.timeout.write_seconds == 3
    assert policy.timeout.pool_seconds == 4
    assert policy.retry.max_attempts == 2
    assert policy.retry.backoff_seconds == 0.1
    assert policy.retry.jitter is False
    assert policy.retry.honour_retry_after is False
    assert policy.breaker.failure_threshold == 7
    assert policy.breaker.reset_after_seconds == 9


@pytest.mark.parametrize(
    "extra",
    [
        """    http:
      timeout:
        connect_seconds: -1
""",
        """    http:
      retry:
        max_attempts: 0
""",
        """    http:
      breaker:
        failure_threshold: 0
""",
        """    http: not-a-mapping
""",
    ],
)
def test_invalid_http_block_is_rejected(tmp_path: Path, extra: str) -> None:
    path = _write_registry(tmp_path, extra=extra)

    with pytest.raises(HttpConfigurationError):
        load_source_policies(path)


def test_unknown_source_raises() -> None:
    factory = RegistryHttpClientFactory(
        {"eutils": SourceHttpPolicy("eutils", BASE, status="active")},
        contact_email=CONTACT,
    )

    with pytest.raises(HttpConfigurationError):
        factory.for_source("missing")
    asyncio.run(factory.aclose())


def test_pending_status_cannot_be_created(tmp_path: Path) -> None:
    path = _write_registry(tmp_path, status="pending")
    factory = RegistryHttpClientFactory(
        load_source_policies(path), contact_email=CONTACT
    )

    with pytest.raises(HttpConfigurationError):
        factory.for_source("test_source")
    asyncio.run(factory.aclose())


def test_allow_list_contains_only_registry_hosts() -> None:
    allow_list = HostAllowList([BASE, "https://other.example.invalid/base"])

    assert allow_list.is_allowed(f"{BASE}/esearch.fcgi")
    assert allow_list.is_allowed("https://other.example.invalid/x")
    assert not allow_list.is_allowed("https://not-registered.example.invalid/x")
    assert not allow_list.is_allowed("http://eutils.ncbi.nlm.nih.gov/entrez/eutils/x")


def test_allow_list_enforces_host_and_port() -> None:
    allow_list = HostAllowList([BASE, "https://secure.example.invalid:8443/base"])

    assert allow_list.is_allowed(f"{BASE}/esearch.fcgi")
    assert allow_list.is_allowed("https://eutils.ncbi.nlm.nih.gov:443/x")
    assert not allow_list.is_allowed("https://eutils.ncbi.nlm.nih.gov:8443/x")
    assert allow_list.is_allowed("https://secure.example.invalid:8443/x")
    assert not allow_list.is_allowed("https://secure.example.invalid/x")


@pytest.mark.parametrize(
    "entry",
    [
        "http://eutils.ncbi.nlm.nih.gov/x",
        "https:///x",
        "https://user:pass@eutils.ncbi.nlm.nih.gov/x",
        "https://eutils.ncbi.nlm.nih.gov:bad/x",
        "https://eutils.ncbi.nlm.nih.gov:0/x",
        "https://eutils.ncbi.nlm.nih.gov:99999/x",
    ],
)
def test_allow_list_rejects_invalid_entries(entry: str) -> None:
    with pytest.raises(HttpConfigurationError):
        HostAllowList([entry])


def test_allow_list_malformed_netloc_error_suppresses_parser_cause() -> None:
    with pytest.raises(HttpConfigurationError) as error:
        HostAllowList(["https://user:pass/host"])

    assert error.value.__suppress_context__ is True
    assert "pass" not in str(error.value)


def test_source_policy_malformed_netloc_error_suppresses_parser_cause() -> None:
    with pytest.raises(HttpConfigurationError) as error:
        SourceHttpPolicy("test", "https://user:pass/host")

    assert error.value.__suppress_context__ is True
    assert "pass" not in str(error.value)


@pytest.mark.parametrize(
    "base_url",
    [
        "http://eutils.ncbi.nlm.nih.gov/x",
        "https:///x",
        "https://user:pass@eutils.ncbi.nlm.nih.gov/x",
        "https://eutils.ncbi.nlm.nih.gov:bad/x",
        "https://eutils.ncbi.nlm.nih.gov:0/x",
        "https://eutils.ncbi.nlm.nih.gov:99999/x",
        "https://eutils.ncbi.nlm.nih.gov/x y",
        " https://eutils.ncbi.nlm.nih.gov/x",
    ],
)
def test_source_policy_rejects_invalid_base_url(base_url: str) -> None:
    with pytest.raises(HttpConfigurationError):
        SourceHttpPolicy("test", base_url)


def test_factory_caches_clients_and_closes_all() -> None:
    factory = RegistryHttpClientFactory(
        {
            "one": SourceHttpPolicy("one", "https://one.example.invalid", status="active"),
            "two": SourceHttpPolicy("two", "https://two.example.invalid", status="active"),
        },
        contact_email=CONTACT,
    )

    first = factory.for_source("one")
    second = factory.for_source("one")

    assert first is second
    asyncio.run(factory.aclose())
    asyncio.run(factory.aclose())


def test_factory_shares_breaker_for_same_host() -> None:
    factory = RegistryHttpClientFactory(
        {
            "one": SourceHttpPolicy("one", BASE, status="active"),
            "two": SourceHttpPolicy("two", BASE, status="active"),
        },
        contact_email=CONTACT,
    )

    assert factory.for_source("one")._breaker is factory.for_source("two")._breaker
    asyncio.run(factory.aclose())


def test_from_env_requires_contact_email(tmp_path: Path) -> None:
    path = _write_registry(tmp_path)

    with pytest.raises(HttpConfigurationError):
        RegistryHttpClientFactory.from_env(path, env={})


def test_from_env_uses_contact_email(tmp_path: Path) -> None:
    path = _write_registry(tmp_path)
    factory = RegistryHttpClientFactory.from_env(
        path, env={"CIP_CONTACT_EMAIL": CONTACT}, version="1.2.3"
    )

    client = factory.for_source("test_source")

    assert client.user_agent == f"CIP/1.2.3 (mailto:{CONTACT})"
    asyncio.run(factory.aclose())


def test_factory_client_uses_registry_breaker(tmp_path: Path) -> None:
    extra = """    http:
      retry:
        max_attempts: 1
      breaker:
        failure_threshold: 1
        reset_after_seconds: 30
"""
    path = _write_registry(tmp_path, extra=extra)
    factory = RegistryHttpClientFactory(
        load_source_policies(path),
        contact_email=CONTACT,
        transport=httpx.MockTransport(lambda request: httpx.Response(503)),
    )
    client = factory.for_source("test_source")

    with pytest.raises(HttpError) as error:
        asyncio.run(client.get("probe"))
    assert error.value.kind == "SourceUnavailable"

    with pytest.raises(HttpError):
        asyncio.run(client.get("probe"))
    asyncio.run(factory.aclose())
