"""FastMCP registrations for the S02 Literature source tools."""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal

from mcp.server.fastmcp import FastMCP

from servers.s02_literature.adapters import SearchFilters
from servers.s02_literature.schemas import (
    ConvertIdsEnvelope,
    GetPublicationEnvelope,
    SearchPubmedEnvelope,
)
from servers.s02_literature.tools.dependencies import S02Dependencies, get_dependencies

DependencyProvider = Callable[[], S02Dependencies]

ID_TYPES = Literal["auto", "pmid", "pmcid", "mid", "doi"]
SORT_VALUES = Literal["relevance", "pub_date"]


def register_publication_tools(
    mcp: FastMCP,
    *,
    dependencies: DependencyProvider = get_dependencies,
) -> None:
    """Register the three MCP-2.3 source tools on ``mcp``."""

    @mcp.tool()
    async def search_pubmed(
        query: str,
        *,
        retmax: int = 20,
        retstart: int = 0,
        publication_types: list[str] | None = None,
        language: str | None = None,
        mesh_terms: list[str] | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        sort: SORT_VALUES | None = None,
    ) -> SearchPubmedEnvelope:
        """Search PubMed and return PMIDs with ESummary summaries in the universal envelope."""
        filters = SearchFilters(
            publication_types=tuple(publication_types or ()),
            language=language,
            mesh_terms=tuple(mesh_terms or ()),
            date_from=date_from,
            date_to=date_to,
            sort=sort,
        )
        return await dependencies().pubmed.search(
            query,
            retmax=retmax,
            retstart=retstart,
            filters=filters,
        )

    @mcp.tool()
    async def get_publication(pmids: list[str]) -> GetPublicationEnvelope:
        """Fetch PubMed publication details for PMIDs from EFetch XML in the universal envelope."""
        return await dependencies().pubmed.get_publication(pmids)

    @mcp.tool()
    async def convert_ids(
        ids: list[str],
        *,
        idtype: ID_TYPES = "auto",
    ) -> ConvertIdsEnvelope:
        """Convert PMID, PMCID, DOI or MID identifiers with the PMC ID Converter."""
        return await dependencies().idconv.convert_ids(ids, idtype=idtype)
