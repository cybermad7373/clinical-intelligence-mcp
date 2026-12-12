"""In-process asynchronous token bucket for CIP MCP servers (MCP-2.2).

The bucket implements the :class:`~shared.rate_limit.RateLimiter` port with one
bucket per :class:`~shared.rate_limit.KeyTier`. A key's ``source_id`` is the
registry *limit group*, not the registry source id, so two sources that share an
upstream budget (``eutils`` and ``pmc_idconv`` in the ``ncbi`` group) consume the
same bucket.

Distributed limiting (Upstash/Redis) is deferred; this bucket is process-local,
which matches the single-instance P0 deployment (DECISIONS.md M26).
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from shared.rate_limit import KeyTier, RateLimiter, RateLimitPolicy

_TOKEN_EPSILON = 1e-9
"""Absolute token tolerance for the refill boundary.

Floating-point refill can land a few ulps below the requested amount, which
would otherwise produce a sub-nanosecond wait that never advances the clock
(a busy spin in production, a hang with an injected clock). The shortfall is
far below any documented limit, so it is treated as satisfied.
"""


@dataclass(slots=True)
class _BucketState:
    """Mutable per-key bucket state.

    ``updated_at`` is a high-water mark in monotonic seconds. It never moves
    backwards: a clock rollback freezes refill until the clock catches up
    instead of minting tokens.
    """

    tokens: float
    updated_at: float


class InProcessRateLimiter(RateLimiter):
    """Token bucket with one bucket and one lock per :class:`KeyTier`."""

    def __init__(
        self,
        policy: RateLimitPolicy,
        *,
        clock: Callable[[], float] | None = None,
        sleep: Callable[[float], Awaitable[None]] | None = None,
    ) -> None:
        self._policy = policy
        self._clock: Callable[[], float] = clock or time.monotonic
        self._sleep: Callable[[float], Awaitable[None]] = sleep or asyncio.sleep
        self._buckets: dict[KeyTier, _BucketState] = {}
        self._locks: dict[KeyTier, asyncio.Lock] = {}

    async def acquire(self, key: KeyTier, *, tokens: int = 1) -> None:
        """Wait until ``tokens`` are available for ``key``, then consume them.

        Raises:
            RateLimitConfigurationError: no documented limit for ``key``.
            ValueError: ``tokens`` is not between 1 and the burst capacity.
        """
        limit = self._policy.limit_for(key)
        if tokens <= 0:
            raise ValueError("tokens must be greater than 0")
        if tokens > limit.requests:
            raise ValueError(
                f"tokens must not exceed the burst capacity of {limit.requests}"
            )

        capacity = float(limit.requests)
        refill_per_second = limit.requests / limit.per_seconds
        state, lock = self._bucket_for(key, capacity)

        while True:
            async with lock:
                now = self._clock()
                # Monotonic high-water mark: a rolled-back clock must neither
                # rewind ``updated_at`` nor credit the same interval twice.
                effective_now = max(now, state.updated_at)
                elapsed = effective_now - state.updated_at
                state.tokens = min(
                    capacity, state.tokens + elapsed * refill_per_second
                )
                state.updated_at = effective_now
                if (
                    state.tokens >= tokens
                    or tokens - state.tokens <= _TOKEN_EPSILON
                ):
                    state.tokens = max(0.0, state.tokens - tokens)
                    return
                wait = (tokens - state.tokens) / refill_per_second

            # Sleep outside the lock so waiters never block other acquirers.
            await self._sleep(wait)

    def _bucket_for(
        self, key: KeyTier, capacity: float
    ) -> tuple[_BucketState, asyncio.Lock]:
        """Return the bucket and lock for ``key``, creating both on first use.

        There is no ``await`` between the lookups and the inserts, so a single
        event loop cannot interleave two creators of the same key.
        """
        state = self._buckets.get(key)
        if state is None:
            state = _BucketState(tokens=capacity, updated_at=self._clock())
            self._buckets[key] = state
        lock = self._locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[key] = lock
        return state, lock


__all__ = ["InProcessRateLimiter"]
