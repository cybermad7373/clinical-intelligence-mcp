"""Registry-backed factory for source HTTP clients (MCP-1.2)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

import httpx

from shared.http_client.breaker import BreakerPolicy, CircuitBreakerRegistry
from shared.http_client.client import HostAllowList, HttpxHttpClient, RandomFn, SleepFn
from shared.http_client.errors import HttpConfigurationError
from shared.http_client.policy import CONTACT_PLACEHOLDER, SourceHttpPolicy, host_from_url
from shared.http_client.registry import load_source_policies


class RegistryHttpClientFactory:
    """Creates one client per source from ``registry/sources.yaml`` policy."""

    def __init__(
        self,
        policies: Mapping[str, SourceHttpPolicy],
        *,
        contact_email: str,
        version: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        breaker: CircuitBreakerRegistry | None = None,
        sleep: SleepFn | None = None,
        random_fn: RandomFn | None = None,
    ) -> None:
        if not policies:
            raise HttpConfigurationError("at least one source policy is required")

        self._policies = dict(policies)
        self._contact_email = contact_email
        self._version = version
        self._transport = transport
        self._sleep = sleep
        self._random_fn = random_fn
        self._allow_list = HostAllowList(
            [policy.base_url for policy in self._policies.values()]
        )

        breaker_policies: dict[str, BreakerPolicy] = {
            host_from_url(policy.base_url): policy.breaker
            for policy in self._policies.values()
            if host_from_url(policy.base_url)
        }
        self._breaker = breaker or CircuitBreakerRegistry(policies=breaker_policies)
        self._clients: dict[str, HttpxHttpClient] = {}

    @classmethod
    def from_env(
        cls,
        registry_path: Path | str | None = None,
        *,
        env: Mapping[str, str] | None = None,
        version: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> RegistryHttpClientFactory:
        environment = env if env is not None else os.environ
        contact_email = environment.get("CIP_CONTACT_EMAIL", "").strip()
        if not contact_email or contact_email == CONTACT_PLACEHOLDER:
            raise HttpConfigurationError(
                "CIP_CONTACT_EMAIL is not set; a shared mailbox is required (Q7)"
            )
        return cls(
            load_source_policies(registry_path),
            contact_email=contact_email,
            version=version,
            transport=transport,
        )

    def for_source(self, source_id: str) -> HttpxHttpClient:
        policy = self._policies.get(source_id)
        if policy is None:
            raise HttpConfigurationError(f"unknown source: {source_id!r}")
        if policy.status != "active":
            raise HttpConfigurationError(
                f"source {source_id!r} is not active in the registry"
            )

        client = self._clients.get(source_id)
        if client is None:
            client = HttpxHttpClient(
                policy=policy,
                contact_email=self._contact_email,
                allow_list=self._allow_list,
                breaker=self._breaker,
                version=self._version,
                transport=self._transport,
                sleep=self._sleep,
                random_fn=self._random_fn,
            )
            self._clients[source_id] = client
        return client

    async def aclose(self) -> None:
        clients = tuple(self._clients.values())
        self._clients.clear()
        for client in clients:
            await client.aclose()


__all__ = ["RegistryHttpClientFactory"]
