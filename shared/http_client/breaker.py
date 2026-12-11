"""Process-local per-host circuit breaker for the shared HTTP client."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from time import monotonic

from shared.http_client.errors import HttpError

DEFAULT_FAILURE_THRESHOLD = 5
DEFAULT_RESET_AFTER_SECONDS = 30.0


@dataclass(frozen=True, slots=True)
class BreakerPolicy:
    """Circuit-breaker thresholds; process-local and per host."""

    failure_threshold: int = DEFAULT_FAILURE_THRESHOLD
    reset_after_seconds: float = DEFAULT_RESET_AFTER_SECONDS

    def __post_init__(self) -> None:
        if self.failure_threshold < 1:
            raise ValueError("failure_threshold must be at least 1")
        if self.reset_after_seconds <= 0:
            raise ValueError("reset_after_seconds must be greater than 0")


@dataclass(slots=True)
class _BreakerState:
    failures: int = 0
    opened_at: float | None = None
    half_open_in_flight: bool = False


@dataclass(frozen=True, slots=True)
class ProbeLease:
    """Token returned for the single half-open probe allowed per host."""

    host: str


class CircuitBreakerRegistry:
    """Tracks one breaker state per host and shares it across clients."""

    def __init__(
        self,
        policy: BreakerPolicy | None = None,
        *,
        clock: Callable[[], float] = monotonic,
        policies: Mapping[str, BreakerPolicy] | None = None,
    ) -> None:
        self._policy = policy or BreakerPolicy()
        self._clock = clock
        self._policies = {
            host.strip().lower(): value for host, value in (policies or {}).items()
        }
        self._states: dict[str, _BreakerState] = {}

    def _policy_for(self, host: str) -> BreakerPolicy:
        return self._policies.get(host.strip().lower(), self._policy)

    def _state(self, host: str) -> _BreakerState:
        key = host.strip().lower()
        return self._states.setdefault(key, _BreakerState())

    def before_request(self, host: str) -> ProbeLease | None:
        """Allow a request, or fail fast when the host breaker is open.

        Returns a lease when the request is the single half-open probe for the
        host. Callers must pass that lease to :meth:`release` when the request
        finishes, so cancellation cannot leave the probe permanently in flight.
        """
        state = self._state(host)
        if state.opened_at is None:
            return None

        policy = self._policy_for(host)
        elapsed = self._clock() - state.opened_at
        if elapsed < policy.reset_after_seconds:
            remaining = policy.reset_after_seconds - elapsed
            raise HttpError(
                "SourceUnavailable",
                f"circuit open for host {host}",
                retry_after=max(0.0, remaining),
            )

        if state.half_open_in_flight:
            raise HttpError(
                "SourceUnavailable",
                f"circuit half-open probe already in flight for host {host}",
                retry_after=0.0,
            )
        state.half_open_in_flight = True
        return ProbeLease(host)

    def release(self, lease: ProbeLease | None) -> None:
        """Release a half-open probe slot without changing breaker state."""
        if lease is None:
            return
        self._state(lease.host).half_open_in_flight = False

    def record_success(self, host: str) -> None:
        """Close the breaker after a reachable response."""
        state = self._state(host)
        state.failures = 0
        state.opened_at = None
        state.half_open_in_flight = False

    def record_failure(self, host: str) -> None:
        """Count a retryable outage and open the breaker at the threshold."""
        state = self._state(host)
        now = self._clock()

        if state.opened_at is not None:
            # A failed half-open probe reopens the breaker for another period.
            state.opened_at = now
            state.half_open_in_flight = False
            return

        state.failures += 1
        if state.failures >= self._policy_for(host).failure_threshold:
            state.opened_at = now


__all__ = [
    "DEFAULT_FAILURE_THRESHOLD",
    "DEFAULT_RESET_AFTER_SECONDS",
    "BreakerPolicy",
    "CircuitBreakerRegistry",
    "ProbeLease",
]
