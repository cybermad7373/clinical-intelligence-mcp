"""Read-only loader for the ``rate_limit_policy`` block in ``registry/sources.yaml``.

MCP-2.2 adds the optional ``rate_limit_policy`` block beside the human-readable
``rate_limit`` string. ``rate_limit`` stays the probe-facing value; the block
supplies numeric ``requests`` and ``per_seconds`` values and a ``group`` that
identifies the shared bucket (for example ``ncbi``). A source without the block
has no documented numeric limit and fails closed.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from shared.rate_limit import KeyTier, RateLimit, RateLimitPolicy

DEFAULT_REGISTRY_PATH = Path(__file__).resolve().parents[2] / "registry" / "sources.yaml"

ANONYMOUS_TIER = "anonymous"
"""Key tier for requests without an API key."""

API_KEY_TIER = "api_key"
"""Key tier for requests that send an API key."""

_TIER_KEYS = frozenset({"requests", "per_seconds"})


class RateLimitConfigurationError(RuntimeError):
    """Raised when the registry or a key has no usable rate-limit policy."""


@dataclass(frozen=True, slots=True)
class SourceRateLimitPolicy:
    """Documented limits for one registry source, grouped by bucket."""

    source_id: str
    group: str
    tiers: Mapping[str, RateLimit]


class RegistryRateLimitPolicy(RateLimitPolicy):
    """Resolve limits from registry rows; keys carry the limit group."""

    def __init__(self, policies: Mapping[str, SourceRateLimitPolicy]) -> None:
        self._policies = dict(policies)
        groups: dict[str, dict[str, RateLimit]] = {}
        for source_id, policy in self._policies.items():
            tiers = groups.setdefault(policy.group, {})
            for tier, limit in policy.tiers.items():
                existing = tiers.get(tier)
                if existing is not None and existing != limit:
                    raise RateLimitConfigurationError(
                        f"group {policy.group!r} has conflicting {tier!r} limits "
                        f"(source {source_id!r})"
                    )
                tiers[tier] = limit
        self._groups = groups

    def limit_for(self, key: KeyTier) -> RateLimit:
        """Return the documented limit for ``key`` or raise; never guess one."""
        tiers = self._groups.get(key.source_id)
        if tiers is None:
            raise RateLimitConfigurationError(
                f"no rate-limit policy for group {key.source_id!r}"
            )
        limit = tiers.get(key.tier)
        if limit is None:
            raise RateLimitConfigurationError(
                f"no rate-limit policy for group {key.source_id!r} "
                f"tier {key.tier!r}"
            )
        return limit

    def key_for(self, source_id: str, *, tier: str = ANONYMOUS_TIER) -> KeyTier:
        """Build the bucket key for a registry source and key tier."""
        policy = self._policies.get(source_id)
        if policy is None:
            raise RateLimitConfigurationError(f"unknown source: {source_id!r}")
        if tier not in policy.tiers:
            raise RateLimitConfigurationError(
                f"source {source_id!r} has no rate-limit tier {tier!r}"
            )
        return KeyTier(policy.group, tier)

    def group_for(self, source_id: str) -> str:
        """Return the limit group of ``source_id``."""
        policy = self._policies.get(source_id)
        if policy is None:
            raise RateLimitConfigurationError(f"unknown source: {source_id!r}")
        return policy.group

    def tiers_for(self, source_id: str) -> tuple[str, ...]:
        """Return the documented tier names of ``source_id``, sorted."""
        policy = self._policies.get(source_id)
        if policy is None:
            raise RateLimitConfigurationError(f"unknown source: {source_id!r}")
        return tuple(sorted(policy.tiers))


def _mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise RateLimitConfigurationError(f"{label} must be a mapping")
    return value


def _positive_int(mapping: Mapping[str, Any], key: str, label: str) -> int:
    value = mapping.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise RateLimitConfigurationError(f"{label}.{key} must be an integer")
    if value < 1:
        raise RateLimitConfigurationError(f"{label}.{key} must be at least 1")
    return value


def _positive_number(mapping: Mapping[str, Any], key: str, label: str) -> float:
    value = mapping.get(key)
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise RateLimitConfigurationError(f"{label}.{key} must be a number")
    try:
        number = float(value)
    except OverflowError as exc:
        raise RateLimitConfigurationError(
            f"{label}.{key} is too large to represent as a float"
        ) from exc
    if not math.isfinite(number):
        raise RateLimitConfigurationError(f"{label}.{key} must be finite")
    if number <= 0:
        raise RateLimitConfigurationError(f"{label}.{key} must be greater than 0")
    return number


def _tier_limit(value: Any, label: str) -> RateLimit:
    tier = _mapping(value, label)
    unknown = set(tier) - _TIER_KEYS
    if unknown:
        raise RateLimitConfigurationError(
            f"{label} has unknown keys: {sorted(unknown)}"
        )
    requests_value = _positive_int(tier, "requests", label)
    per_seconds = _positive_number(tier, "per_seconds", label)
    try:
        refill_per_second = requests_value / per_seconds
    except OverflowError as exc:
        raise RateLimitConfigurationError(
            f"{label}.requests / {label}.per_seconds is too large to represent "
            "as a float"
        ) from exc
    if not math.isfinite(refill_per_second):
        raise RateLimitConfigurationError(
            f"{label} refill rate must be finite: "
            f"{requests_value} requests / {per_seconds} seconds"
        )
    return RateLimit(requests=requests_value, per_seconds=per_seconds)


def _source_policy(
    row: Mapping[str, Any], label: str
) -> SourceRateLimitPolicy | None:
    source_id = row.get("id")
    if not isinstance(source_id, str) or not source_id.strip():
        raise RateLimitConfigurationError(f"{label}.id must be a non-empty string")

    block = row.get("rate_limit_policy")
    if block is None:
        return None

    policy = _mapping(block, f"{label}.rate_limit_policy")
    group = policy.get("group")
    if not isinstance(group, str) or not group.strip():
        raise RateLimitConfigurationError(
            f"{label}.rate_limit_policy.group must be a non-empty string"
        )

    tiers_value = policy.get("tiers")
    if not isinstance(tiers_value, Mapping) or not tiers_value:
        raise RateLimitConfigurationError(
            f"{label}.rate_limit_policy.tiers must be a non-empty mapping"
        )

    tiers: dict[str, RateLimit] = {}
    for tier_name, limit_value in tiers_value.items():
        if not isinstance(tier_name, str) or not tier_name.strip():
            raise RateLimitConfigurationError(
                f"{label}.rate_limit_policy.tiers has a blank tier name"
            )
        tiers[tier_name] = _tier_limit(
            limit_value, f"{label}.rate_limit_policy.tiers.{tier_name}"
        )

    return SourceRateLimitPolicy(
        source_id=source_id.strip(), group=group.strip(), tiers=tiers
    )


def load_rate_limit_policies(
    path: Path | str | None = None,
) -> RegistryRateLimitPolicy:
    """Load every registry row that declares a ``rate_limit_policy`` block.

    ``registry/sources.yaml`` remains the source of truth (M3). A missing file,
    invalid YAML or malformed block raises ``RateLimitConfigurationError``; a
    row without the block is simply not rate limited by this loader.
    """
    registry_path = Path(path) if path is not None else DEFAULT_REGISTRY_PATH
    try:
        raw = yaml.safe_load(registry_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RateLimitConfigurationError(
            f"registry not found: {registry_path}"
        ) from exc
    except yaml.YAMLError as exc:
        raise RateLimitConfigurationError(
            f"registry is not valid YAML: {registry_path}"
        ) from exc

    document = _mapping(raw, "registry")
    rows = document.get("sources")
    if not isinstance(rows, list) or not rows:
        raise RateLimitConfigurationError("registry.sources must be a non-empty list")

    policies: dict[str, SourceRateLimitPolicy] = {}
    for index, row in enumerate(rows):
        label = f"registry.sources[{index}]"
        policy = _source_policy(_mapping(row, label), label)
        if policy is None:
            continue
        if policy.source_id in policies:
            raise RateLimitConfigurationError(
                f"duplicate source id in registry: {policy.source_id!r}"
            )
        policies[policy.source_id] = policy

    return RegistryRateLimitPolicy(policies)


__all__ = [
    "ANONYMOUS_TIER",
    "API_KEY_TIER",
    "DEFAULT_REGISTRY_PATH",
    "RateLimitConfigurationError",
    "RegistryRateLimitPolicy",
    "SourceRateLimitPolicy",
    "load_rate_limit_policies",
]
