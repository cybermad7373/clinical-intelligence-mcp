"""Typed response models for the S02 Literature `health` tool.

Server-local response contract for the MCP-0.2 scaffold. Per DECISIONS.md M22,
``shared/`` stays interface-only, so these models live with the server that owns
them. They generate the JSON Schema FastMCP advertises for ``health`` and mirror
the universal response envelope in TRD section 7.4 and
``servers/s02_literature/manifest.yaml``.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

NOT_REPORTED = "Not reported"
"""AGENTS.md section 9 sentinel for fields with no upstream source value."""

NO_SOURCE_WARNING = (
    "No source was consulted; this is a server health check and no upstream "
    "PubMed request was made."
)
NO_HASH_WARNING = (
    "No payload hash was generated because no source payload was retrieved."
)


class _ForbidExtra(BaseModel):
    """Reject unknown keys so the generated schema stays closed."""

    model_config = ConfigDict(extra="forbid")


class Provenance(_ForbidExtra):
    """Source provenance; every field is unavailable for a health check."""

    source_name: str
    source_record_id: str
    source_url: str
    retrieved_at: str
    source_updated_at: str
    license_class: str
    payload_sha256: str

    @classmethod
    def unavailable(cls) -> Provenance:
        """Return provenance that reports every field as not reported."""
        return cls(
            source_name=NOT_REPORTED,
            source_record_id=NOT_REPORTED,
            source_url=NOT_REPORTED,
            retrieved_at=NOT_REPORTED,
            source_updated_at=NOT_REPORTED,
            license_class=NOT_REPORTED,
            payload_sha256=NOT_REPORTED,
        )


class Derivation(_ForbidExtra):
    """Derivation metadata; empty for the source-free health check."""

    method: str | None
    inputs: list[Any]
    formula_ref: str | None
    confidence: float | None

    @classmethod
    def not_derived(cls) -> Derivation:
        """Return derivation metadata describing no derivation."""
        return cls(method=None, inputs=[], formula_ref=None, confidence=None)


class HealthData(_ForbidExtra):
    """Payload of the health response."""

    server: Literal["s02_literature"]
    status: Literal["healthy"]


class HealthEnvelope(_ForbidExtra):
    """Universal response envelope returned by the `health` tool."""

    data: HealthData
    provenance: Provenance
    derivation: Derivation
    warnings: list[str]
    partial: bool

    @classmethod
    def health_check(cls) -> HealthEnvelope:
        """Build the response for a source-free server health check."""
        return cls(
            data=HealthData(server="s02_literature", status="healthy"),
            provenance=Provenance.unavailable(),
            derivation=Derivation.not_derived(),
            warnings=[NO_SOURCE_WARNING, NO_HASH_WARNING],
            partial=False,
        )


__all__ = [
    "NO_HASH_WARNING",
    "NO_SOURCE_WARNING",
    "NOT_REPORTED",
    "Derivation",
    "HealthData",
    "HealthEnvelope",
    "Provenance",
]
