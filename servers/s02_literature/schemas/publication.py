"""Typed models for the S02 ``search_pubmed`` and ``get_publication`` tools.

Search models are filled from PubMed ESearch and ESummary responses; detail
models are filled from EFetch XML responses. Both are returned inside the
universal response envelope. Missing scalar fields use the ``"Not reported"``
sentinel; list fields stay empty when the source reports nothing.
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


class PublicationDetail(StrictModel):
    """One PubMed record as returned by EFetch."""

    pmid: str
    title: str
    abstract: str
    authors: list[str]
    journal: str
    publication_date: str
    publication_types: list[str]
    doi: str
    pmcid: str
    mesh_terms: list[str]
    keywords: list[str]


class GetPublicationData(StrictModel):
    """Payload of ``get_publication``: requested PMIDs and details."""

    requested_pmids: list[str]
    publications: list[PublicationDetail]


class GetPublicationEnvelope(StrictModel):
    """Universal response envelope returned by ``get_publication``."""

    data: GetPublicationData
    provenance: Provenance
    derivation: Derivation
    warnings: list[str]
    partial: bool


__all__ = [
    "GetPublicationData",
    "GetPublicationEnvelope",
    "PublicationDetail",
    "PublicationSummary",
    "SearchPubmedData",
    "SearchPubmedEnvelope",
]
