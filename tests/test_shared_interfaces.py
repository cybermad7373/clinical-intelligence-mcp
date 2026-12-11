"""Offline smoke tests for the MCP-0.2 shared interfaces.

These tests make no network calls and require no cloud services. They prove the
nine in-scope packages import and that the declared types and model shells are
usable. Run with pytest once it is installed, or directly with plain Python.
"""

from __future__ import annotations

from importlib import import_module, util

SHARED_PACKAGES = (
    "shared.auth",
    "shared.cache",
    "shared.http_client",
    "shared.math_engine",
    "shared.pagination",
    "shared.provenance",
    "shared.rate_limit",
    "shared.schemas",
    "shared.testing",
)


def test_shared_packages_import() -> None:
    for name in SHARED_PACKAGES:
        assert import_module(name) is not None


def test_canonical_models_are_pydantic_shells() -> None:
    from shared.schemas import (
        Concept,
        Dataset,
        DrugIdentity,
        DrugLabel,
        Indicator,
        Provider,
        Publication,
        SafetyCount,
        TrialRecord,
    )

    models = (
        TrialRecord,
        Publication,
        DrugLabel,
        DrugIdentity,
        SafetyCount,
        Concept,
        Indicator,
        Provider,
        Dataset,
    )
    for model in models:
        assert model().model_dump() == {}
        interim = model(pmid="123")
        assert interim.model_dump() == {"pmid": "123"}


def test_interface_types_construct() -> None:
    from shared.http_client import RetryPolicy, TimeoutPolicy
    from shared.pagination import Page, PaginationStrategy
    from shared.provenance import Derivation, Envelope, Provenance
    from shared.rate_limit import KeyTier, RateLimit

    timeout = TimeoutPolicy(1.0, 2.0, 2.0, 1.0)
    assert timeout.connect_seconds == 1.0
    assert RetryPolicy().max_attempts == 3
    assert RateLimit(5, 1.0).requests == 5
    assert KeyTier("eutils", "anonymous").source_id == "eutils"
    assert Page(items=[]).items == []
    assert PaginationStrategy.CURSOR == "cursor"

    provenance = Provenance(
        source_name="eutils",
        source_record_id="1",
        source_url="https://example.test/1",
        retrieved_at="2026-12-09T00:00:00Z",
        source_updated_at=None,
        license_class="public-domain",
        payload_sha256="0" * 64,
    )
    derivation = Derivation()
    envelope: Envelope = {
        "data": {},
        "provenance": provenance,
        "derivation": derivation,
        "warnings": [],
        "partial": False,
    }
    assert envelope["partial"] is False


def test_excluded_packages_are_absent() -> None:
    for name in ("shared.telemetry", "shared.utils"):
        assert util.find_spec(name) is None
