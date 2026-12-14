"""Typed models shared by S02 literature tool responses.

They mirror the universal response envelope in TRD section 7.4. The
server-local models stay here because ``shared/`` is interface-only (M22).
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict

NOT_REPORTED = "Not reported"
"""AGENTS.md section 9 sentinel for fields with no upstream source value."""


class StrictModel(BaseModel):
    """Reject unknown keys so the generated schema stays closed."""

    model_config = ConfigDict(extra="forbid")


class Provenance(StrictModel):
    """Source provenance attached to every tool response."""

    source_name: str
    source_record_id: str
    source_url: str
    retrieved_at: str
    source_updated_at: str
    license_class: str | None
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


class Derivation(StrictModel):
    """Derivation metadata; empty for non-derived tools."""

    method: str | None
    inputs: list[Any]
    formula_ref: str | None
    confidence: float | None

    @classmethod
    def not_derived(cls) -> Derivation:
        """Return derivation metadata describing no derivation."""
        return cls(method=None, inputs=[], formula_ref=None, confidence=None)
