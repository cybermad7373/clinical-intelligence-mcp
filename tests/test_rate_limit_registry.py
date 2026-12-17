"""Offline tests for the MCP-2.2 registry rate-limit policy loader.

Every test writes a temporary ``sources.yaml``; no network and no real registry
mutation.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

import shared.rate_limit as rate_limit_module
from shared.rate_limit import (
    ANONYMOUS_TIER,
    API_KEY_TIER,
    DEFAULT_REGISTRY_PATH,
    InProcessRateLimiter,
    KeyTier,
    RateLimit,
    RateLimitConfigurationError,
    RateLimiter,
    RateLimitPolicy,
    SourceRateLimitPolicy,
    load_rate_limit_policies,
)

ROW_TEMPLATE = """\
  - id: {source_id}
    server: s02_literature
    base_url: https://eutils.ncbi.nlm.nih.gov/entrez/eutils
    docs_url: https://example.invalid/docs
    auth: key-optional
    what: test source
    probe: "GET https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    tier: T1
    route: live-api
    rate_limit: "3 req/s without key; 10 req/s with key"
    cost: free
    status: pending
    last_verified_at: null
{block}"""

EXPECTED_EXPORTS = {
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
}


def _rows(*blocks: str | None, ids: tuple[str, ...] = ("eutils",)) -> str:
    rows = [
        ROW_TEMPLATE.format(source_id=source_id, block=block or "")
        for source_id, block in zip(ids, blocks, strict=True)
    ]
    return "sources:\n" + "".join(rows)


def _write(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "sources.yaml"
    path.write_text(body, encoding="utf-8")
    return path


def _registry(tmp_path: Path, block: str | None = None) -> Path:
    return _write(tmp_path, _rows(block))


def _block(*, group: str = "ncbi", tiers: dict[str, str] | None = None) -> str:
    entries = tiers or {"anonymous": "requests: 3, per_seconds: 1.0"}
    lines = ["    rate_limit_policy:", f"      group: {group}", "      tiers:"]
    lines.extend(
        f"        {name}: {{{body}}}" for name, body in entries.items()
    )
    return "\n".join(lines) + "\n"


def _valid_block() -> str:
    return _block(
        tiers={
            ANONYMOUS_TIER: "requests: 3, per_seconds: 1.0",
            API_KEY_TIER: "requests: 10, per_seconds: 1.0",
        }
    )


def _anonymous_block(requests: int) -> str:
    return _block(tiers={ANONYMOUS_TIER: f"requests: {requests}, per_seconds: 1.0"})


def test_valid_block_exposes_both_tiers(tmp_path: Path) -> None:
    path = _registry(tmp_path, _valid_block())
    policy = load_rate_limit_policies(path)

    assert policy.limit_for(KeyTier("ncbi", ANONYMOUS_TIER)) == RateLimit(3, 1.0)
    assert policy.limit_for(KeyTier("ncbi", API_KEY_TIER)) == RateLimit(10, 1.0)


def test_key_for_maps_source_to_group(tmp_path: Path) -> None:
    path = _registry(tmp_path, _valid_block())
    policy = load_rate_limit_policies(path)

    assert policy.key_for("eutils") == KeyTier("ncbi", ANONYMOUS_TIER)
    assert policy.key_for("eutils", tier=API_KEY_TIER) == KeyTier("ncbi", API_KEY_TIER)
    assert policy.group_for("eutils") == "ncbi"
    assert policy.tiers_for("eutils") == (ANONYMOUS_TIER, API_KEY_TIER)


def test_repository_registry_declares_the_ncbi_group() -> None:
    policy = load_rate_limit_policies()

    assert policy.group_for("eutils") == "ncbi"
    assert policy.limit_for(policy.key_for("eutils")) == RateLimit(3, 1.0)
    assert policy.limit_for(policy.key_for("eutils", tier=API_KEY_TIER)) == RateLimit(
        10, 1.0
    )


def test_repository_registry_maps_pmc_idconv_to_shared_ncbi_bucket() -> None:
    policy = load_rate_limit_policies()

    assert policy.group_for("pmc_idconv") == "ncbi"
    assert policy.key_for("pmc_idconv") == KeyTier("ncbi", ANONYMOUS_TIER)
    assert policy.key_for("pmc_idconv") == policy.key_for("eutils")
    assert policy.limit_for(policy.key_for("pmc_idconv")) == RateLimit(3, 1.0)
    assert policy.tiers_for("pmc_idconv") == (ANONYMOUS_TIER,)


def test_repository_registry_keeps_the_prose_rate_limit() -> None:
    raw = yaml.safe_load(DEFAULT_REGISTRY_PATH.read_text(encoding="utf-8"))
    row = next(item for item in raw["sources"] if item["id"] == "eutils")

    assert isinstance(row["rate_limit"], str)
    assert row["rate_limit"].strip()


def test_missing_block_fails_closed(tmp_path: Path) -> None:
    path = _registry(tmp_path, None)
    policy = load_rate_limit_policies(path)

    with pytest.raises(RateLimitConfigurationError):
        policy.limit_for(KeyTier("ncbi", ANONYMOUS_TIER))

    with pytest.raises(RateLimitConfigurationError):
        policy.key_for("eutils")


@pytest.mark.parametrize(
    "body",
    [
        "requests: 0, per_seconds: 1.0",
        "requests: -1, per_seconds: 1.0",
        "requests: '3', per_seconds: 1.0",
        "requests: 3, per_seconds: 0",
        "requests: 3, per_seconds: -1.0",
    ],
)
def test_invalid_numbers_are_rejected(tmp_path: Path, body: str) -> None:
    path = _registry(tmp_path, _block(tiers={ANONYMOUS_TIER: body}))

    with pytest.raises(RateLimitConfigurationError) as excinfo:
        load_rate_limit_policies(path)

    assert ANONYMOUS_TIER in str(excinfo.value)


@pytest.mark.parametrize("literal", [".nan", ".inf"])
def test_non_finite_per_seconds_is_rejected(tmp_path: Path, literal: str) -> None:
    path = _registry(
        tmp_path,
        _block(tiers={ANONYMOUS_TIER: f"requests: 3, per_seconds: {literal}"}),
    )

    with pytest.raises(RateLimitConfigurationError) as excinfo:
        load_rate_limit_policies(path)

    assert "must be finite" in str(excinfo.value)


def test_subnormal_per_seconds_refill_overflow_is_rejected(tmp_path: Path) -> None:
    path = _registry(
        tmp_path,
        _block(tiers={ANONYMOUS_TIER: "requests: 3, per_seconds: 5.0e-324"}),
    )

    with pytest.raises(RateLimitConfigurationError) as excinfo:
        load_rate_limit_policies(path)

    assert "must be finite" in str(excinfo.value)


def test_unrepresentable_per_seconds_is_rejected(tmp_path: Path) -> None:
    huge = "1" + "0" * 400
    path = _registry(
        tmp_path,
        _block(tiers={ANONYMOUS_TIER: f"requests: 3, per_seconds: {huge}"}),
    )

    with pytest.raises(RateLimitConfigurationError) as excinfo:
        load_rate_limit_policies(path)

    assert "per_seconds is too large" in str(excinfo.value)


def test_typo_in_tier_key_is_rejected(tmp_path: Path) -> None:
    path = _registry(
        tmp_path, _block(tiers={ANONYMOUS_TIER: "requests: 3, per_second: 1.0"})
    )

    with pytest.raises(RateLimitConfigurationError) as excinfo:
        load_rate_limit_policies(path)

    assert "per_second" in str(excinfo.value)


@pytest.mark.parametrize(
    "block",
    [
        "    rate_limit_policy:\n"
        "      tiers:\n"
        "        anonymous: {requests: 3, per_seconds: 1.0}\n",
        "    rate_limit_policy:\n"
        "      group: ''\n"
        "      tiers:\n"
        "        anonymous: {requests: 3, per_seconds: 1.0}\n",
        "    rate_limit_policy:\n"
        "      group: 7\n"
        "      tiers:\n"
        "        anonymous: {requests: 3, per_seconds: 1.0}\n",
    ],
)
def test_invalid_group_is_rejected(tmp_path: Path, block: str) -> None:
    path = _registry(tmp_path, block)

    with pytest.raises(RateLimitConfigurationError):
        load_rate_limit_policies(path)


@pytest.mark.parametrize(
    "block",
    [
        "    rate_limit_policy:\n      group: ncbi\n",
        "    rate_limit_policy:\n      group: ncbi\n      tiers: {}\n",
        "    rate_limit_policy:\n      group: ncbi\n      tiers: []\n",
    ],
)
def test_invalid_tiers_are_rejected(tmp_path: Path, block: str) -> None:
    path = _registry(tmp_path, block)

    with pytest.raises(RateLimitConfigurationError):
        load_rate_limit_policies(path)


def test_conflicting_group_limits_are_rejected(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        _rows(
            _anonymous_block(3),
            _anonymous_block(5),
            ids=("eutils", "pmc_idconv"),
        ),
    )

    with pytest.raises(RateLimitConfigurationError):
        load_rate_limit_policies(path)


def test_identical_group_limits_share_one_bucket(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        _rows(
            _anonymous_block(3),
            _anonymous_block(3),
            ids=("eutils", "pmc_idconv"),
        ),
    )
    policy = load_rate_limit_policies(path)

    assert policy.key_for("eutils") == policy.key_for("pmc_idconv")


def test_bad_yaml_is_rejected(tmp_path: Path) -> None:
    path = _write(tmp_path, "sources: [unclosed")

    with pytest.raises(RateLimitConfigurationError):
        load_rate_limit_policies(path)


def test_missing_file_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(RateLimitConfigurationError):
        load_rate_limit_policies(tmp_path / "does-not-exist.yaml")


def test_empty_sources_is_rejected(tmp_path: Path) -> None:
    path = _write(tmp_path, "sources: []\n")

    with pytest.raises(RateLimitConfigurationError):
        load_rate_limit_policies(path)


def test_unknown_source_raises(tmp_path: Path) -> None:
    path = _registry(tmp_path, _valid_block())
    policy = load_rate_limit_policies(path)

    with pytest.raises(RateLimitConfigurationError):
        policy.key_for("missing")
    with pytest.raises(RateLimitConfigurationError):
        policy.group_for("missing")
    with pytest.raises(RateLimitConfigurationError):
        policy.tiers_for("missing")


def test_implementations_satisfy_the_ports(tmp_path: Path) -> None:
    path = _registry(tmp_path, _valid_block())
    policy = load_rate_limit_policies(path)

    assert isinstance(policy, RateLimitPolicy)
    assert isinstance(InProcessRateLimiter(policy), RateLimiter)


def test_public_api_is_exactly_twelve_names() -> None:
    assert set(rate_limit_module.__all__) == EXPECTED_EXPORTS
    assert len(rate_limit_module.__all__) == 12
    for name in EXPECTED_EXPORTS:
        assert getattr(rate_limit_module, name) is not None


def test_source_policy_dataclass_is_frozen() -> None:
    policy = SourceRateLimitPolicy("eutils", "ncbi", {ANONYMOUS_TIER: RateLimit(3, 1.0)})

    with pytest.raises(AttributeError):
        policy.group = "other"  # type: ignore[misc]
