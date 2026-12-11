"""Distributed rate limiting ports shared by CIP MCP servers.

Interface-level placeholders for MCP-0.2 (M22). Limits come from the registry;
no Redis, Upstash or other cloud integration is implemented here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class RateLimit:
    """A documented limit: ``requests`` per ``per_seconds``."""

    requests: int
    per_seconds: float


@dataclass(frozen=True, slots=True)
class KeyTier:
    """Rate-limit key: one bucket per source and key tier."""

    source_id: str
    tier: str


@runtime_checkable
class RateLimiter(Protocol):
    """A per-source, per-tier token bucket."""

    async def acquire(self, key: KeyTier, *, tokens: int = 1) -> None: ...


@runtime_checkable
class RateLimitPolicy(Protocol):
    """Resolves the documented limit for a source and key tier."""

    def limit_for(self, key: KeyTier) -> RateLimit: ...
