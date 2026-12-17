"""Typed response models for the S02 Literature server.

Server-local response contracts for the MCP-0.2 scaffold, the MCP-2.1
``search_pubmed`` tool and the MCP-2.3 ``get_publication`` and PMC ID Converter
adapter slices. Per DECISIONS.md M22, ``shared/`` stays interface-only, so these
models live with the server that owns them. They generate the JSON Schema FastMCP advertises
and mirror the universal response envelope in TRD section 7.4 and
``servers/s02_literature/manifest.yaml``.
"""

from __future__ import annotations

from typing import Literal

from servers.s02_literature.schemas.common import (
    NOT_REPORTED,
    Derivation,
    Provenance,
    StrictModel,
)
from servers.s02_literature.schemas.id_converter import (
    ConvertIdsData,
    ConvertIdsEnvelope,
    IdMapping,
)
from servers.s02_literature.schemas.publication import (
    GetPublicationData,
    GetPublicationEnvelope,
    PublicationDetail,
    PublicationSummary,
    SearchPubmedData,
    SearchPubmedEnvelope,
)

NO_SOURCE_WARNING = (
    "No source was consulted; this is a server health check and no upstream "
    "PubMed request was made."
)
NO_HASH_WARNING = (
    "No payload hash was generated because no source payload was retrieved."
)


class HealthData(StrictModel):
    """Payload of the health response."""

    server: Literal["s02_literature"]
    status: Literal["healthy"]


class HealthEnvelope(StrictModel):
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
    "ConvertIdsData",
    "ConvertIdsEnvelope",
    "GetPublicationData",
    "GetPublicationEnvelope",
    "IdMapping",
    "NO_HASH_WARNING",
    "NO_SOURCE_WARNING",
    "NOT_REPORTED",
    "Derivation",
    "HealthData",
    "HealthEnvelope",
    "Provenance",
    "PublicationDetail",
    "PublicationSummary",
    "SearchPubmedData",
    "SearchPubmedEnvelope",
]
