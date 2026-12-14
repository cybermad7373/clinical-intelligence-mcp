"""Provenance and envelope builders shared by CIP MCP servers.

MCP-0.2 (M22) introduced these types and protocols as interface-level
placeholders. MCP-1.3 adds a minimal concrete implementation: a SHA-256 payload
hasher plus builders for the provenance block and the universal response
envelope (TRD section 7.4).

The pending ``cip-contracts`` models (MCP-1.1) are intentionally not defined
here. The dataclasses below remain the MCP-0.2 ports and may later be replaced
by, or re-export, the published contract models; see DECISIONS.md M25.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol, TypedDict, runtime_checkable

NOT_REPORTED = "Not reported"
"""AGENTS.md sentinel for fields with no upstream source value."""


@dataclass(frozen=True, slots=True)
class Provenance:
    """Source and payload provenance attached to every tool response."""

    source_name: str
    source_record_id: str
    source_url: str
    retrieved_at: str
    source_updated_at: str | None
    license_class: str | None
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
        license_class: str | None,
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


def sha256_hex(payload: bytes) -> str:
    """Return the lowercase hex SHA-256 digest of raw upstream payload bytes.

    Hashing operates on the bytes exactly as received. Payloads are never
    re-serialised or canonicalised first, so the digest identifies the raw
    upstream response and changes if the source changes its representation.
    """

    return hashlib.sha256(payload).hexdigest()


def sha256_parts(*parts: bytes) -> str:
    """Hash several raw payloads with unambiguous, length-prefixed framing.

    A tool that calls more than one upstream endpoint (for example PubMed
    ESearch then ESummary) must still expose one ``payload_sha256``. Each part
    is framed as an 8-byte big-endian length followed by the bytes, so
    ``("a", "bc")`` and ``("ab", "c")`` produce different digests. The digest is
    the SHA-256 of the concatenated frames, in call order.
    """

    digest = hashlib.sha256()
    for part in parts:
        digest.update(len(part).to_bytes(8, "big"))
        digest.update(part)
    return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class Sha256PayloadHasher:
    """Concrete :class:`PayloadHasher` backed by :func:`sha256_hex`."""

    def sha256(self, payload: bytes) -> str:
        return sha256_hex(payload)


def _reported(value: str) -> str:
    """Return ``value`` unchanged, or the sentinel when it is blank."""

    return value if value.strip() else NOT_REPORTED


def _optional_reported(value: str | None) -> str | None:
    """Preserve ``None``; substitute the sentinel only for a blank string."""

    return None if value is None else _reported(value)


@dataclass(frozen=True, slots=True)
class DefaultProvenanceBuilder:
    """Build a :class:`Provenance` block and hash the raw source payload.

    Blank required metadata becomes ``"Not reported"`` per AGENTS.md.
    ``source_updated_at`` and ``license_class`` keep their declared
    ``str | None`` types: ``None`` means the source did not report a value,
    while a blank string is treated as missing metadata.
    """

    hasher: PayloadHasher = field(default_factory=Sha256PayloadHasher)

    def build(
        self,
        *,
        source_name: str,
        source_record_id: str,
        source_url: str,
        retrieved_at: str,
        source_updated_at: str | None,
        license_class: str | None,
        payload: bytes,
    ) -> Provenance:
        return Provenance(
            source_name=_reported(source_name),
            source_record_id=_reported(source_record_id),
            source_url=_reported(source_url),
            retrieved_at=_reported(retrieved_at),
            source_updated_at=_optional_reported(source_updated_at),
            license_class=_optional_reported(license_class),
            payload_sha256=self.hasher.sha256(payload),
        )


class DefaultEnvelopeBuilder:
    """Assemble the universal response envelope from TRD section 7.4."""

    def build(
        self,
        *,
        data: Any,
        provenance: Provenance,
        derivation: Derivation,
        warnings: Sequence[str] = (),
        partial: bool = False,
    ) -> Envelope:
        envelope: Envelope = {
            "data": data,
            "provenance": provenance,
            "derivation": derivation,
            "warnings": list(warnings),
            "partial": partial,
        }
        return envelope


__all__ = [
    "NOT_REPORTED",
    "DefaultEnvelopeBuilder",
    "DefaultProvenanceBuilder",
    "Derivation",
    "Envelope",
    "EnvelopeBuilder",
    "PayloadHasher",
    "Provenance",
    "ProvenanceBuilder",
    "Sha256PayloadHasher",
    "sha256_hex",
    "sha256_parts",
]
