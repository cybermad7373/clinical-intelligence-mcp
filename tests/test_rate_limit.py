"""Offline tests for the MCP-2.2 in-process token bucket.

No network and no wall-clock sleeps: every limiter under test receives a fake
monotonic clock and a fake sleep that advances that clock.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

import pytest

from shared.rate_limit import (
    ANONYMOUS_TIER,
    API_KEY_TIER,
    InProcessRateLimiter,
    KeyTier,
    RateLimit,
    RateLimitConfigurationError,
    RegistryRateLimitPolicy,
    SourceRateLimitPolicy,
)

TOLERANCE = 1e-9


class FakeClock:
    """Deterministic monotonic clock; ``advance`` accepts negative values."""

    def __init__(self, start: float = 1_000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def make_sleeper(
    clock: FakeClock, waits: list[float]
) -> Callable[[float], Awaitable[None]]:
    async def sleep(seconds: float) -> None:
        waits.append(seconds)
        await asyncio.sleep(0)  # real yield point so concurrent tasks interleave
        clock.advance(seconds)

    return sleep


def policy_with(
    *,
    anonymous: tuple[int, float] = (3, 1.0),
    api_key: tuple[int, float] = (10, 1.0),
) -> RegistryRateLimitPolicy:
    return RegistryRateLimitPolicy(
        {
            "eutils": SourceRateLimitPolicy(
                source_id="eutils",
                group="ncbi",
                tiers={
                    ANONYMOUS_TIER: RateLimit(*anonymous),
                    API_KEY_TIER: RateLimit(*api_key),
                },
            )
        }
    )


def test_burst_capacity_is_immediate() -> None:
    async def scenario() -> None:
        clock = FakeClock()
        waits: list[float] = []
        policy = policy_with()
        limiter = InProcessRateLimiter(
            policy, clock=clock, sleep=make_sleeper(clock, waits)
        )
        key = policy.key_for("eutils")

        for _ in range(3):
            await limiter.acquire(key)

        assert waits == []

    asyncio.run(scenario())


def test_fourth_request_waits_for_refill() -> None:
    async def scenario() -> None:
        clock = FakeClock()
        waits: list[float] = []
        policy = policy_with()
        limiter = InProcessRateLimiter(
            policy, clock=clock, sleep=make_sleeper(clock, waits)
        )
        key = policy.key_for("eutils")

        for _ in range(4):
            await limiter.acquire(key)

        assert len(waits) == 1
        assert waits[0] == pytest.approx(1 / 3, abs=TOLERANCE)

    asyncio.run(scenario())


def test_refill_after_idling_restores_the_burst() -> None:
    async def scenario() -> None:
        clock = FakeClock()
        waits: list[float] = []
        policy = policy_with()
        limiter = InProcessRateLimiter(
            policy, clock=clock, sleep=make_sleeper(clock, waits)
        )
        key = policy.key_for("eutils")

        for _ in range(3):
            await limiter.acquire(key)
        clock.advance(1.0)
        for _ in range(3):
            await limiter.acquire(key)

        assert waits == []

    asyncio.run(scenario())


def test_idle_time_cannot_exceed_the_burst_capacity() -> None:
    async def scenario() -> None:
        clock = FakeClock()
        waits: list[float] = []
        policy = policy_with()
        limiter = InProcessRateLimiter(
            policy, clock=clock, sleep=make_sleeper(clock, waits)
        )
        key = policy.key_for("eutils")

        for _ in range(3):
            await limiter.acquire(key)
        clock.advance(3_600.0)
        for _ in range(3):
            await limiter.acquire(key)
        await limiter.acquire(key)

        assert len(waits) == 1
        assert waits[0] == pytest.approx(1 / 3, abs=TOLERANCE)

    asyncio.run(scenario())


def test_key_tiers_use_separate_buckets() -> None:
    async def scenario() -> None:
        clock = FakeClock()
        waits: list[float] = []
        policy = policy_with()
        limiter = InProcessRateLimiter(
            policy, clock=clock, sleep=make_sleeper(clock, waits)
        )
        anonymous = policy.key_for("eutils")
        keyed = policy.key_for("eutils", tier=API_KEY_TIER)

        for _ in range(3):
            await limiter.acquire(anonymous)
        assert waits == []

        await limiter.acquire(keyed)
        assert waits == []

        for _ in range(9):
            await limiter.acquire(keyed)
        assert waits == []

        await limiter.acquire(keyed)
        assert len(waits) == 1
        assert waits[0] == pytest.approx(0.1, abs=TOLERANCE)

    asyncio.run(scenario())


def test_sources_in_one_group_share_a_bucket() -> None:
    async def scenario() -> None:
        clock = FakeClock()
        waits: list[float] = []
        policy = RegistryRateLimitPolicy(
            {
                "eutils": SourceRateLimitPolicy(
                    "eutils", "ncbi", {ANONYMOUS_TIER: RateLimit(3, 1.0)}
                ),
                "pmc_idconv": SourceRateLimitPolicy(
                    "pmc_idconv", "ncbi", {ANONYMOUS_TIER: RateLimit(3, 1.0)}
                ),
            }
        )
        limiter = InProcessRateLimiter(
            policy, clock=clock, sleep=make_sleeper(clock, waits)
        )
        eutils_key = policy.key_for("eutils")
        idconv_key = policy.key_for("pmc_idconv")

        assert eutils_key == idconv_key

        await limiter.acquire(eutils_key)
        await limiter.acquire(eutils_key)
        await limiter.acquire(idconv_key)
        assert waits == []

        await limiter.acquire(idconv_key)
        assert len(waits) == 1
        assert waits[0] == pytest.approx(1 / 3, abs=TOLERANCE)

    asyncio.run(scenario())


def test_concurrent_requests_never_exceed_three_per_second() -> None:
    async def scenario() -> None:
        clock = FakeClock()
        waits: list[float] = []
        policy = policy_with()
        limiter = InProcessRateLimiter(
            policy, clock=clock, sleep=make_sleeper(clock, waits)
        )
        key = policy.key_for("eutils")

        await asyncio.gather(*(limiter.acquire(key) for _ in range(10)))

        assert len(waits) == 7
        assert all(wait == pytest.approx(1 / 3, abs=TOLERANCE) for wait in waits)
        assert clock.now == pytest.approx(1_000.0 + 7 / 3, abs=1e-6)

    asyncio.run(scenario())


def test_concurrent_requests_allow_ten_per_second_with_a_key() -> None:
    async def scenario() -> None:
        clock = FakeClock()
        waits: list[float] = []
        policy = policy_with()
        limiter = InProcessRateLimiter(
            policy, clock=clock, sleep=make_sleeper(clock, waits)
        )
        key = policy.key_for("eutils", tier=API_KEY_TIER)

        await asyncio.gather(*(limiter.acquire(key) for _ in range(11)))

        assert len(waits) == 1
        assert waits[0] == pytest.approx(0.1, abs=TOLERANCE)
        assert clock.now == pytest.approx(1_000.1, abs=1e-6)

    asyncio.run(scenario())


def test_tokens_above_capacity_are_rejected_without_consuming() -> None:
    async def scenario() -> None:
        clock = FakeClock()
        waits: list[float] = []
        policy = policy_with()
        limiter = InProcessRateLimiter(
            policy, clock=clock, sleep=make_sleeper(clock, waits)
        )
        key = policy.key_for("eutils")

        with pytest.raises(ValueError):
            await limiter.acquire(key, tokens=4)

        for _ in range(3):
            await limiter.acquire(key)
        assert waits == []

    asyncio.run(scenario())


def test_non_positive_tokens_are_rejected() -> None:
    async def scenario() -> None:
        clock = FakeClock()
        policy = policy_with()
        limiter = InProcessRateLimiter(policy, clock=clock, sleep=make_sleeper(clock, []))
        key = policy.key_for("eutils")

        with pytest.raises(ValueError):
            await limiter.acquire(key, tokens=0)

    asyncio.run(scenario())


def test_unknown_group_and_tier_raise() -> None:
    async def scenario() -> None:
        clock = FakeClock()
        policy = RegistryRateLimitPolicy(
            {
                "eutils": SourceRateLimitPolicy(
                    "eutils", "ncbi", {ANONYMOUS_TIER: RateLimit(3, 1.0)}
                )
            }
        )
        limiter = InProcessRateLimiter(policy, clock=clock, sleep=make_sleeper(clock, []))

        with pytest.raises(RateLimitConfigurationError):
            await limiter.acquire(KeyTier("other", ANONYMOUS_TIER))

        with pytest.raises(RateLimitConfigurationError):
            await limiter.acquire(KeyTier("ncbi", API_KEY_TIER))

    asyncio.run(scenario())


def test_cancellation_does_not_leak_a_token() -> None:
    async def scenario() -> None:
        clock = FakeClock()
        waits: list[float] = []
        gate = {"block": True}
        started = asyncio.Event()
        release = asyncio.Event()

        async def sleep(seconds: float) -> None:
            if gate["block"]:
                started.set()
                await release.wait()
            waits.append(seconds)
            await asyncio.sleep(0)
            clock.advance(seconds)

        policy = policy_with(anonymous=(2, 1.0))
        limiter = InProcessRateLimiter(policy, clock=clock, sleep=sleep)
        key = policy.key_for("eutils")

        await limiter.acquire(key)
        await limiter.acquire(key)
        assert waits == []

        pending = asyncio.create_task(limiter.acquire(key))
        await started.wait()
        pending.cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending

        # 1 token refills in 0.5 s at 2 req/s; a leaked deduction would leave
        # the bucket at -1 and the next acquire would have to wait.
        gate["block"] = False
        waits.clear()
        clock.advance(0.5)
        await limiter.acquire(key)
        assert waits == []

    asyncio.run(scenario())


def test_buckets_of_different_groups_are_independent() -> None:
    async def scenario() -> None:
        clock = FakeClock()
        waits: list[float] = []
        policy = RegistryRateLimitPolicy(
            {
                "eutils": SourceRateLimitPolicy(
                    "eutils", "ncbi", {ANONYMOUS_TIER: RateLimit(1, 1.0)}
                ),
                "other": SourceRateLimitPolicy(
                    "other", "other_group", {ANONYMOUS_TIER: RateLimit(1, 1.0)}
                ),
            }
        )
        limiter = InProcessRateLimiter(
            policy, clock=clock, sleep=make_sleeper(clock, waits)
        )

        await limiter.acquire(policy.key_for("eutils"))
        waits.clear()
        await limiter.acquire(policy.key_for("other"))

        assert waits == []

    asyncio.run(scenario())


def test_clock_rollback_freezes_refill_then_recovers() -> None:
    async def scenario() -> None:
        clock = FakeClock(1_000.0)
        waits: list[float] = []
        marks: list[float] = []
        policy = policy_with()
        key = policy.key_for("eutils")
        holder: dict[str, InProcessRateLimiter] = {}

        async def sleep(seconds: float) -> None:
            waits.append(seconds)
            marks.append(holder["limiter"]._buckets[key].updated_at)
            await asyncio.sleep(0)
            clock.advance(seconds)

        limiter = InProcessRateLimiter(policy, clock=clock, sleep=sleep)
        holder["limiter"] = limiter

        for _ in range(3):
            await limiter.acquire(key)
        assert waits == []

        state = limiter._buckets[key]
        assert state.updated_at == pytest.approx(1_000.0)

        # Clock rollback: the high-water mark must not rewind.
        clock.advance(-1.0)
        assert clock.now == pytest.approx(999.0)
        assert state.updated_at == pytest.approx(1_000.0)

        await limiter.acquire(key)

        # Four sleeps: the first three land exactly on the 1000.0 high-water
        # mark, where elapsed is still 0; the fourth crosses it.
        assert len(waits) == 4
        assert all(wait == pytest.approx(1 / 3, abs=TOLERANCE) for wait in waits)
        assert sum(waits) == pytest.approx(4 / 3, abs=TOLERANCE)
        assert len(marks) == 4
        assert all(mark == pytest.approx(1_000.0, abs=TOLERANCE) for mark in marks)
        assert state.updated_at == pytest.approx(1_000.0 + 1 / 3)
        assert clock.now == pytest.approx(999.0 + 4 / 3)

        # No double credit: normal 3 req/s refill resumes after recovery.
        waits.clear()
        await limiter.acquire(key)
        assert len(waits) == 1
        assert waits[0] == pytest.approx(1 / 3, abs=TOLERANCE)

        clock.advance(1.0)
        waits.clear()
        for _ in range(3):
            await limiter.acquire(key)
        assert waits == []

        await limiter.acquire(key)
        assert len(waits) == 1
        assert waits[0] == pytest.approx(1 / 3, abs=TOLERANCE)

        # Conservation: 3 initial tokens plus 3 req/s over the 2 s the fake
        # clock advanced equals the 9 acquisitions above.
        assert clock.now == pytest.approx(1_002.0, abs=1e-6)

    asyncio.run(scenario())


def test_fractional_window_is_supported() -> None:
    async def scenario() -> None:
        clock = FakeClock()
        waits: list[float] = []
        policy = policy_with(anonymous=(2, 0.5), api_key=(10, 1.0))
        limiter = InProcessRateLimiter(
            policy, clock=clock, sleep=make_sleeper(clock, waits)
        )
        key = policy.key_for("eutils")

        await limiter.acquire(key)
        await limiter.acquire(key)
        await limiter.acquire(key)

        assert len(waits) == 1
        assert waits[0] == pytest.approx(0.25, abs=TOLERANCE)

    asyncio.run(scenario())


class _FailOncePolicy:
    """Policy stub that fails the first resolution, then delegates."""

    def __init__(self, limit: RateLimit) -> None:
        self._limit = limit
        self.calls = 0

    def limit_for(self, key: KeyTier) -> RateLimit:
        self.calls += 1
        if self.calls == 1:
            raise RateLimitConfigurationError("simulated policy failure")
        return self._limit


def test_failed_policy_resolution_leaves_no_bucket_state() -> None:
    async def scenario() -> None:
        clock = FakeClock()
        waits: list[float] = []
        limiter = InProcessRateLimiter(
            _FailOncePolicy(RateLimit(3, 1.0)),
            clock=clock,
            sleep=make_sleeper(clock, waits),
        )
        key = KeyTier("ncbi", ANONYMOUS_TIER)

        with pytest.raises(RateLimitConfigurationError):
            await limiter.acquire(key)

        for _ in range(3):
            await limiter.acquire(key)
        assert waits == []

    asyncio.run(scenario())
