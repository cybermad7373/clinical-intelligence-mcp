"""Provenance and envelope ports shared by CIP MCP servers.

Interface-level placeholders for MCP-0.2 (M22). The envelope shape follows TRD
section 7.4; hashing is declared as a port, not implemented here.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol, TypedDict, runtime_checkable


@dataclass(frozen=True, slots=True)
class Provenance:
    """Source and payload provenance attached to every tool response."""

    source_name: str
    source_record_id: str
    source_url: str
    retrieved_at: str
    source_updated_at: str | None
    license_class: str
    payload_sha256: str


@dataclass(frozen=True, slots=True)
class Derivation:
    """Derivation metadata for class D tools; null/empty for other classes."""

    method: str | None = None
    inputs: Sequence[Mapping[str, Any]] = ()
    formula_ref: str | None = None
    confidence: float | None = None


class Envelope(TypedDict):
    """Universal response envelope from TRD section 7.4."""

    data: Any
    provenance: Provenance
    derivation: Derivation
    warnings: list[str]
    partial: bool


@runtime_checkable
class PayloadHasher(Protocol):
    """SHA-256 of the raw upstream payload."""

    def sha256(self, payload: bytes) -> str: ...


@runtime_checkable
class ProvenanceBuilder(Protocol):
    """Builds the provenance block for one source record."""

    def build(
        self,
        *,
        source_name: str,
        source_record_id: str,
        source_url: str,
        retrieved_at: str,
        source_updated_at: str | None,
        license_class: str,
        payload: bytes,
    ) -> Provenance: ...


@runtime_checkable
class EnvelopeBuilder(Protocol):
    """Assembles the universal response envelope."""

    def build(
        self,
        *,
        data: Any,
        provenance: Provenance,
        derivation: Derivation,
        warnings: Sequence[str] = (),
        partial: bool = False,
    ) -> Envelope: ...
