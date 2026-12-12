"""Token-bucket rate limiting ports and the in-process implementation.

MCP-2.2 ships the ports plus the P0 in-process token bucket; Redis, Upstash and
other distributed integrations are deferred (DECISIONS.md M26). Limits come from
``registry/sources.yaml`` and must never be exceeded.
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
    """Rate-limit key: one bucket per limit group and key tier."""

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


# Imported after the definitions above so the submodules can use them without a
# circular-import failure; see ``shared/http_client/__init__.py`` for the pattern.
from shared.rate_limit.bucket import InProcessRateLimiter  # noqa: E402
from shared.rate_limit.registry import (  # noqa: E402
    ANONYMOUS_TIER,
    API_KEY_TIER,
    DEFAULT_REGISTRY_PATH,
    RateLimitConfigurationError,
    RegistryRateLimitPolicy,
    SourceRateLimitPolicy,
    load_rate_limit_policies,
)

__all__ = [
    "ANONYMOUS_TIER",
    "API_KEY_TIER",
    "DEFAULT_REGISTRY_PATH",
    "InProcessRateLimiter",
    "KeyTier",
    "RateLimit",
    "RateLimitConfigurationError",
    "RateLimitPolicy",
    "RateLimiter",
    "RegistryRateLimitPolicy",
    "SourceRateLimitPolicy",
    "load_rate_limit_policies",
]
