"""Offline state-machine tests for the per-host circuit breaker (MCP-1.2)."""

from __future__ import annotations

import pytest

from shared.http_client import (
    BreakerPolicy,
    CircuitBreakerRegistry,
    HttpError,
)


class _Clock:
    def __init__(self) -> None:
        self.value = 0.0

    def __call__(self) -> float:
        return self.value


def _registry(threshold: int = 2, reset: float = 30.0) -> tuple[CircuitBreakerRegistry, _Clock]:
    clock = _Clock()
    registry = CircuitBreakerRegistry(
        BreakerPolicy(failure_threshold=threshold, reset_after_seconds=reset),
        clock=clock,
    )
    return registry, clock


def test_closed_breaker_allows_requests() -> None:
    registry, _clock = _registry()

    registry.before_request("eutils.ncbi.nlm.nih.gov")
    registry.record_success("eutils.ncbi.nlm.nih.gov")

    registry.before_request("eutils.ncbi.nlm.nih.gov")


def test_threshold_opens_breaker() -> None:
    registry, _clock = _registry(threshold=2)

    registry.record_failure("host.example")
    registry.before_request("host.example")
    registry.record_failure("host.example")

    with pytest.raises(HttpError) as error:
        registry.before_request("host.example")
    assert error.value.kind == "SourceUnavailable"


def test_open_breaker_reports_remaining_retry_after() -> None:
    registry, clock = _registry(threshold=1, reset=30.0)
    registry.record_failure("host.example")
    clock.value = 10.0

    with pytest.raises(HttpError) as error:
        registry.before_request("host.example")

    assert error.value.retry_after == pytest.approx(20.0)


def test_half_open_allows_one_probe_after_reset() -> None:
    registry, clock = _registry(threshold=1, reset=30.0)
    registry.record_failure("host.example")
    clock.value = 30.0

    registry.before_request("host.example")

    with pytest.raises(HttpError) as error:
        registry.before_request("host.example")
    assert error.value.retry_after == 0.0


def test_released_half_open_probe_allows_another_probe() -> None:
    registry, clock = _registry(threshold=1, reset=30.0)
    registry.record_failure("host.example")
    clock.value = 30.0

    lease = registry.before_request("host.example")
    registry.release(lease)

    registry.before_request("host.example")


def test_release_without_lease_is_a_noop() -> None:
    registry, _clock = _registry()

    registry.release(None)


def test_successful_probe_closes_breaker() -> None:
    registry, clock = _registry(threshold=1, reset=30.0)
    registry.record_failure("host.example")
    clock.value = 30.0
    registry.before_request("host.example")

    registry.record_success("host.example")
    registry.before_request("host.example")


def test_failed_probe_reopens_breaker() -> None:
    registry, clock = _registry(threshold=1, reset=30.0)
    registry.record_failure("host.example")
    clock.value = 30.0
    registry.before_request("host.example")

    registry.record_failure("host.example")

    with pytest.raises(HttpError):
        registry.before_request("host.example")


def test_success_resets_failure_count() -> None:
    registry, _clock = _registry(threshold=2)

    registry.record_failure("host.example")
    registry.record_success("host.example")
    registry.record_failure("host.example")

    registry.before_request("host.example")


def test_breakers_are_isolated_per_host() -> None:
    registry, _clock = _registry(threshold=1)

    registry.record_failure("one.example")

    registry.before_request("two.example")


def test_policy_validation_rejects_invalid_thresholds() -> None:
    with pytest.raises(ValueError):
        BreakerPolicy(failure_threshold=0)
    with pytest.raises(ValueError):
        BreakerPolicy(reset_after_seconds=0)
