"""Typed models for the S02 PMC ID Converter adapter slice.

The mapping fields mirror the four identifier types supported by the official
PMC ID Converter: PMID, PMCID, DOI and MID. Missing scalar fields use the
``"Not reported"`` sentinel, and the models are returned inside the universal
response envelope.
"""

from __future__ import annotations

from servers.s02_literature.schemas.common import Derivation, Provenance, StrictModel


class IdMapping(StrictModel):
    """One requested identifier and the IDs PMC knows for its article."""

    requested_id: str
    pmid: str
    pmcid: str
    doi: str
    mid: str


class ConvertIdsData(StrictModel):
    """Payload of the PMC ID Converter adapter response."""

    requested_ids: list[str]
    idtype: str
    mappings: list[IdMapping]


class ConvertIdsEnvelope(StrictModel):
    """Universal response envelope returned by the ID Converter adapter."""

    data: ConvertIdsData
    provenance: Provenance
    derivation: Derivation
    warnings: list[str]
    partial: bool


__all__ = [
    "ConvertIdsData",
    "ConvertIdsEnvelope",
    "IdMapping",
]
