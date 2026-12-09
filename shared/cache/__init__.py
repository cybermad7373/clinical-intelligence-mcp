"""Response cache ports shared by CIP MCP servers.

Interface-level placeholders for MCP-0.2 (M22). TTL and licence flags come from
the registry; no Redis, Upstash or other cloud integration is implemented here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class CachePolicy:
    """Cache behaviour resolved from the registry for one source."""

    ttl_seconds: float | None
    no_store: bool = False


@runtime_checkable
class CacheKey(Protocol):
    """Builds tenant-namespaced keys so T5 content never leaks across tenants."""

    def for_source(
        self,
        *,
        tenant_id: str | None,
        source_id: str,
        suffix: str,
    ) -> str: ...


@runtime_checkable
class Cache(Protocol):
    """Async response cache."""

    async def get(self, key: str) -> Any | None: ...

    async def set(self, key: str, value: Any, *, policy: CachePolicy) -> None: ...

    async def delete(self, key: str) -> None: ...
