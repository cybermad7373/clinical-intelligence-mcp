"""Read-only loader for the source HTTP policy in ``registry/sources.yaml``."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

from shared.http_client import RetryPolicy, TimeoutPolicy
from shared.http_client.breaker import BreakerPolicy
from shared.http_client.errors import HttpConfigurationError
from shared.http_client.policy import (
    DEFAULT_BACKOFF_SECONDS,
    DEFAULT_CONNECT_SECONDS,
    DEFAULT_MAX_ATTEMPTS,
    DEFAULT_POOL_SECONDS,
    DEFAULT_READ_SECONDS,
    DEFAULT_WRITE_SECONDS,
    SourceHttpPolicy,
)

DEFAULT_REGISTRY_PATH = Path(__file__).resolve().parents[2] / "registry" / "sources.yaml"


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise HttpConfigurationError(f"{label} must be a mapping")
    return value


def _positive_number(
    mapping: Mapping[str, Any], key: str, default: float, label: str
) -> float:
    value = mapping.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise HttpConfigurationError(f"{label}.{key} must be a number")
    if value <= 0:
        raise HttpConfigurationError(f"{label}.{key} must be greater than 0")
    return float(value)


def _non_negative_number(
    mapping: Mapping[str, Any], key: str, default: float, label: str
) -> float:
    value = mapping.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise HttpConfigurationError(f"{label}.{key} must be a number")
    if value < 0:
        raise HttpConfigurationError(f"{label}.{key} must not be negative")
    return float(value)


def _positive_int(mapping: Mapping[str, Any], key: str, default: int, label: str) -> int:
    value = mapping.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise HttpConfigurationError(f"{label}.{key} must be an integer")
    if value < 1:
        raise HttpConfigurationError(f"{label}.{key} must be at least 1")
    return value


def _boolean(mapping: Mapping[str, Any], key: str, default: bool, label: str) -> bool:
    value = mapping.get(key, default)
    if not isinstance(value, bool):
        raise HttpConfigurationError(f"{label}.{key} must be a boolean")
    return value


def _timeout_policy(http: Mapping[str, Any], label: str) -> TimeoutPolicy:
    timeout = _mapping(http.get("timeout", {}), f"{label}.http.timeout")
    return TimeoutPolicy(
        connect_seconds=_positive_number(
            timeout, "connect_seconds", DEFAULT_CONNECT_SECONDS, f"{label}.http.timeout"
        ),
        read_seconds=_positive_number(
            timeout, "read_seconds", DEFAULT_READ_SECONDS, f"{label}.http.timeout"
        ),
        write_seconds=_positive_number(
            timeout, "write_seconds", DEFAULT_WRITE_SECONDS, f"{label}.http.timeout"
        ),
        pool_seconds=_positive_number(
            timeout, "pool_seconds", DEFAULT_POOL_SECONDS, f"{label}.http.timeout"
        ),
    )


def _retry_policy(http: Mapping[str, Any], label: str) -> RetryPolicy:
    retry = _mapping(http.get("retry", {}), f"{label}.http.retry")
    return RetryPolicy(
        max_attempts=_positive_int(
            retry, "max_attempts", DEFAULT_MAX_ATTEMPTS, f"{label}.http.retry"
        ),
        backoff_seconds=_non_negative_number(
            retry, "backoff_seconds", DEFAULT_BACKOFF_SECONDS, f"{label}.http.retry"
        ),
        jitter=_boolean(retry, "jitter", True, f"{label}.http.retry"),
        honour_retry_after=_boolean(
            retry, "honour_retry_after", True, f"{label}.http.retry"
        ),
        retry_post=_boolean(retry, "retry_post", False, f"{label}.http.retry"),
    )


def _breaker_policy(http: Mapping[str, Any], label: str) -> BreakerPolicy:
    breaker = _mapping(http.get("breaker", {}), f"{label}.http.breaker")
    try:
        return BreakerPolicy(
            failure_threshold=_positive_int(
                breaker, "failure_threshold", BreakerPolicy().failure_threshold,
                f"{label}.http.breaker",
            ),
            reset_after_seconds=_positive_number(
                breaker, "reset_after_seconds", BreakerPolicy().reset_after_seconds,
                f"{label}.http.breaker",
            ),
        )
    except ValueError as exc:  # BreakerPolicy validates its own ranges.
        raise HttpConfigurationError(f"{label}.http.breaker: {exc}") from exc


def _source_policy(row: Mapping[str, Any], label: str) -> SourceHttpPolicy:
    source_id = row.get("id")
    if not isinstance(source_id, str) or not source_id.strip():
        raise HttpConfigurationError(f"{label}.id must be a non-empty string")

    base_url = row.get("base_url")
    if not isinstance(base_url, str) or not base_url.strip():
        raise HttpConfigurationError(f"{label}.base_url must be a non-empty string")

    status = row.get("status", "pending")
    if not isinstance(status, str):
        raise HttpConfigurationError(f"{label}.status must be a string")

    http = _mapping(row.get("http", {}), f"{label}.http")
    return SourceHttpPolicy(
        source_id=source_id.strip(),
        base_url=base_url.strip(),
        timeout=_timeout_policy(http, label),
        retry=_retry_policy(http, label),
        breaker=_breaker_policy(http, label),
        status=status.strip(),
    )


def load_source_policies(path: Path | str | None = None) -> dict[str, SourceHttpPolicy]:
    """Load every registry row; ``status`` decides runtime visibility later."""
    registry_path = Path(path) if path is not None else DEFAULT_REGISTRY_PATH
    try:
        raw = yaml.safe_load(registry_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise HttpConfigurationError(f"registry not found: {registry_path}") from exc
    except yaml.YAMLError as exc:
        raise HttpConfigurationError(f"registry is not valid YAML: {registry_path}") from exc

    document = _mapping(raw, "registry")
    rows = document.get("sources")
    if not isinstance(rows, list) or not rows:
        raise HttpConfigurationError("registry.sources must be a non-empty list")

    policies: dict[str, SourceHttpPolicy] = {}
    for index, row in enumerate(rows):
        label = f"sources[{index}]"
        policy = _source_policy(_mapping(row, label), label)
        if policy.source_id in policies:
            raise HttpConfigurationError(f"duplicate source id: {policy.source_id}")
        policies[policy.source_id] = policy
    return policies


__all__ = ["DEFAULT_REGISTRY_PATH", "load_source_policies"]
