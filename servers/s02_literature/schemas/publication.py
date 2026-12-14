"""Typed models for the S02 ``search_pubmed`` tool (MCP-2.1).

The adapter fills these models from PubMed ESearch and ESummary responses and
returns them inside the universal response envelope. Missing scalar fields use
the ``"Not reported"`` sentinel; list fields stay empty when the source reports
nothing.
"""

from __future__ import annotations

from servers.s02_literature.schemas.common import Derivation, Provenance, StrictModel


class PublicationSummary(StrictModel):
    """One PubMed record as returned by ESummary."""

    pmid: str
    title: str
    authors: list[str]
    journal: str
    publication_date: str
    publication_types: list[str]
    doi: str
    pmcid: str


class SearchPubmedData(StrictModel):
    """Payload of ``search_pubmed``: paging, PMIDs and their summaries."""

    query: str
    normalized_query: str
    total_count: int
    retstart: int
    retmax: int
    pmids: list[str]
    publications: list[PublicationSummary]


class SearchPubmedEnvelope(StrictModel):
    """Universal response envelope returned by ``search_pubmed``."""

    data: SearchPubmedData
    provenance: Provenance
    derivation: Derivation
    warnings: list[str]
    partial: bool


__all__ = [
    "PublicationSummary",
    "SearchPubmedData",
    "SearchPubmedEnvelope",
]
