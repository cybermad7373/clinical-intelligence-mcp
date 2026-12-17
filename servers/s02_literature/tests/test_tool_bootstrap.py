"""Offline tests for the S02 Literature lazy adapter bootstrap."""

from __future__ import annotations

from pathlib import Path

import pytest

from servers.s02_literature.tools import build_adapters
from shared.http_client import HttpConfigurationError
from shared.rate_limit import ANONYMOUS_TIER, KeyTier, RateLimit

CONTACT = "test@example.invalid"
API_KEY = "test-key"


def _write_registry(tmp_path: Path, *, status: str) -> Path:
    path = tmp_path / "sources.yaml"
    path.write_text(
        """sources:
  - id: eutils
    base_url: https://eutils.ncbi.nlm.nih.gov/entrez/eutils
    status: STATUS
    rate_limit_policy:
      group: ncbi
      tiers:
        anonymous: {requests: 3, per_seconds: 1.0}
        api_key: {requests: 10, per_seconds: 1.0}
  - id: pmc_idconv
    base_url: https://pmc.ncbi.nlm.nih.gov/tools/idconv/api/v1/articles/
    status: STATUS
    rate_limit_policy:
      group: ncbi
      tiers:
        anonymous: {requests: 3, per_seconds: 1.0}
""".replace("STATUS", status),
        encoding="utf-8",
    )
    return path


def test_build_adapters_shares_ncbi_rate_dependencies(tmp_path: Path) -> None:
    registry = _write_registry(tmp_path, status="active")

    dependencies = build_adapters(
        registry_path=registry,
        env={"CIP_CONTACT_EMAIL": CONTACT},
    )

    assert dependencies.pubmed._limiter is dependencies.idconv._limiter
    assert dependencies.pubmed._limiter is dependencies.rate_limiter
    assert dependencies.pubmed._rate_keys is dependencies.idconv._rate_keys
    assert dependencies.pubmed._rate_keys is dependencies.rate_policy

    key = dependencies.rate_policy.key_for("pmc_idconv")
    assert key == dependencies.rate_policy.key_for("eutils")
    assert key == KeyTier("ncbi", ANONYMOUS_TIER)
    assert dependencies.rate_policy.limit_for(key) == RateLimit(3, 1.0)


def test_build_adapters_sends_api_key_only_to_pubmed(tmp_path: Path) -> None:
    registry = _write_registry(tmp_path, status="active")

    dependencies = build_adapters(
        registry_path=registry,
        env={"CIP_CONTACT_EMAIL": CONTACT, "CIP_NCBI_API_KEY": API_KEY},
    )

    assert dependencies.pubmed._api_key == API_KEY
    assert not hasattr(dependencies.idconv, "_api_key")


def test_build_adapters_rejects_pending_sources(tmp_path: Path) -> None:
    registry = _write_registry(tmp_path, status="pending")

    with pytest.raises(HttpConfigurationError, match="not active"):
        build_adapters(
            registry_path=registry,
            env={"CIP_CONTACT_EMAIL": CONTACT},
        )


def test_build_adapters_requires_contact_email(tmp_path: Path) -> None:
    registry = _write_registry(tmp_path, status="active")

    with pytest.raises(HttpConfigurationError, match="CIP_CONTACT_EMAIL"):
        build_adapters(registry_path=registry, env={})
