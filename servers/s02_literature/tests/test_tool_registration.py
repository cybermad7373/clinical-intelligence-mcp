"""Offline contract tests for the S02 Literature FastMCP tool registrations."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import jsonschema
import pytest
import yaml
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError

from servers.s02_literature.adapters import SearchFilters
from servers.s02_literature.schemas import (
    NOT_REPORTED,
    ConvertIdsData,
    ConvertIdsEnvelope,
    Derivation,
    GetPublicationData,
    GetPublicationEnvelope,
    IdMapping,
    Provenance,
    PublicationDetail,
    PublicationSummary,
    SearchPubmedData,
    SearchPubmedEnvelope,
)
from servers.s02_literature.tools import S02Dependencies, register_publication_tools

MANIFEST_PATH = Path(__file__).resolve().parents[1] / "manifest.yaml"

TRD_TOOL_FIELDS = frozenset(
    {
        "name",
        "description",
        "version",
        "class",
        "input_schema",
        "output_schema",
        "permission_class",
        "scope_requirements",
        "timeout",
        "retry_policy",
        "rate_limit",
        "cost_class",
        "cache_policy",
        "provenance_profile",
        "licence_requirements",
        "error_contract",
        "ui_hints",
    }
)


def _search_envelope() -> SearchPubmedEnvelope:
    return SearchPubmedEnvelope(
        data=SearchPubmedData(
            query="asthma therapy",
            normalized_query='"asthma therapy"[All Fields]',
            total_count=1,
            retstart=0,
            retmax=20,
            pmids=["123"],
            publications=[
                PublicationSummary(
                    pmid="123",
                    title="A study",
                    authors=["Author A"],
                    journal="Journal",
                    publication_date="2025",
                    publication_types=["Journal Article"],
                    doi=NOT_REPORTED,
                    pmcid=NOT_REPORTED,
                )
            ],
        ),
        provenance=Provenance.unavailable(),
        derivation=Derivation.not_derived(),
        warnings=[],
        partial=False,
    )


def _publication_envelope() -> GetPublicationEnvelope:
    return GetPublicationEnvelope(
        data=GetPublicationData(
            requested_pmids=["123", "456"],
            publications=[
                PublicationDetail(
                    pmid="123",
                    title="A study",
                    abstract="Abstract",
                    authors=["Author A"],
                    journal="Journal",
                    publication_date="2025",
                    publication_types=["Journal Article"],
                    doi=NOT_REPORTED,
                    pmcid=NOT_REPORTED,
                    mesh_terms=[],
                    keywords=[],
                )
            ],
        ),
        provenance=Provenance.unavailable(),
        derivation=Derivation.not_derived(),
        warnings=["One PMID was not returned."],
        partial=True,
    )


def _idconv_envelope() -> ConvertIdsEnvelope:
    return ConvertIdsEnvelope(
        data=ConvertIdsData(
            requested_ids=["123"],
            idtype="pmid",
            mappings=[
                IdMapping(
                    requested_id="123",
                    pmid="123",
                    pmcid=NOT_REPORTED,
                    doi=NOT_REPORTED,
                    mid=NOT_REPORTED,
                )
            ],
        ),
        provenance=Provenance.unavailable(),
        derivation=Derivation.not_derived(),
        warnings=[],
        partial=False,
    )


class RecordingPubmed:
    """Records tool-to-adapter dispatch without making HTTP requests."""

    def __init__(
        self,
        *,
        search_result: SearchPubmedEnvelope,
        publication_result: GetPublicationEnvelope,
    ) -> None:
        self.search_result = search_result
        self.publication_result = publication_result
        self.search_calls: list[tuple[str, int, int, SearchFilters]] = []
        self.publication_calls: list[list[str]] = []

    async def search(
        self,
        query: str,
        *,
        retmax: int,
        retstart: int,
        filters: SearchFilters,
    ) -> SearchPubmedEnvelope:
        self.search_calls.append((query, retmax, retstart, filters))
        return self.search_result

    async def get_publication(self, pmids: list[str]) -> GetPublicationEnvelope:
        self.publication_calls.append(pmids)
        return self.publication_result


class RecordingIdconv:
    """Records ID Converter dispatch without making HTTP requests."""

    def __init__(self, *, result: ConvertIdsEnvelope) -> None:
        self.result = result
        self.calls: list[tuple[list[str], str]] = []

    async def convert_ids(self, ids: list[str], *, idtype: str) -> ConvertIdsEnvelope:
        self.calls.append((ids, idtype))
        return self.result


def _server() -> tuple[FastMCP, RecordingPubmed, RecordingIdconv]:
    pubmed = RecordingPubmed(
        search_result=_search_envelope(),
        publication_result=_publication_envelope(),
    )
    idconv = RecordingIdconv(result=_idconv_envelope())
    dependencies = cast(
        S02Dependencies,
        SimpleNamespace(pubmed=pubmed, idconv=idconv),
    )
    mcp = FastMCP("s02-tools-test")
    register_publication_tools(mcp, dependencies=lambda: dependencies)
    return mcp, pubmed, idconv


def _manifest_tools() -> dict[str, dict[str, Any]]:
    document = yaml.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))
    return {tool["name"]: tool for tool in document["tools"]}


def _registered_tools(mcp: FastMCP) -> dict[str, Any]:
    return {tool.name: tool for tool in asyncio.run(mcp.list_tools())}


def _structured(result: Any) -> dict[str, Any]:
    return cast(tuple[Any, dict[str, Any]], result)[1]


def test_manifest_has_all_tools_and_trd_fields() -> None:
    tools = _manifest_tools()

    assert set(tools) == {"health", "search_pubmed", "get_publication", "convert_ids"}
    assert all(set(tool) == TRD_TOOL_FIELDS for tool in tools.values())


def test_registered_tool_names_and_input_schemas() -> None:
    mcp, _, _ = _server()
    tools = _registered_tools(mcp)

    assert set(tools) == {"search_pubmed", "get_publication", "convert_ids"}
    assert all(tool.outputSchema is not None for tool in tools.values())

    search_input = tools["search_pubmed"].inputSchema
    assert search_input["required"] == ["query"]
    assert search_input["properties"]["retmax"]["default"] == 20
    assert search_input["properties"]["sort"]["anyOf"][0]["enum"] == [
        "relevance",
        "pub_date",
    ]

    assert tools["get_publication"].inputSchema["required"] == ["pmids"]
    convert_input = tools["convert_ids"].inputSchema
    assert convert_input["required"] == ["ids"]
    assert convert_input["properties"]["idtype"]["enum"] == [
        "auto",
        "pmid",
        "pmcid",
        "mid",
        "doi",
    ]


def test_search_pubmed_dispatches_and_returns_validated_envelope() -> None:
    mcp, pubmed, _ = _server()
    envelope = pubmed.search_result

    result = _structured(
        asyncio.run(
            mcp.call_tool(
                "search_pubmed",
                {
                    "query": "asthma therapy",
                    "retmax": 5,
                    "retstart": 2,
                    "publication_types": ["Journal Article"],
                    "language": "en",
                    "mesh_terms": ["Asthma"],
                    "date_from": "2020",
                    "date_to": "2025",
                    "sort": "relevance",
                },
            )
        )
    )

    assert result == envelope.model_dump(mode="json")
    assert pubmed.search_calls == [
        (
            "asthma therapy",
            5,
            2,
            SearchFilters(
                publication_types=("Journal Article",),
                language="en",
                mesh_terms=("Asthma",),
                date_from="2020",
                date_to="2025",
                sort="relevance",
            ),
        )
    ]

    registered = _registered_tools(mcp)["search_pubmed"]
    manifest_tool = _manifest_tools()["search_pubmed"]
    jsonschema.validate(instance=result, schema=registered.outputSchema)
    jsonschema.validate(instance=result, schema=manifest_tool["output_schema"])


def test_get_publication_dispatches_and_returns_validated_envelope() -> None:
    mcp, pubmed, _ = _server()
    envelope = pubmed.publication_result

    result = _structured(
        asyncio.run(mcp.call_tool("get_publication", {"pmids": ["123", "456"]}))
    )

    assert result == envelope.model_dump(mode="json")
    assert pubmed.publication_calls == [["123", "456"]]

    registered = _registered_tools(mcp)["get_publication"]
    manifest_tool = _manifest_tools()["get_publication"]
    jsonschema.validate(instance=result, schema=registered.outputSchema)
    jsonschema.validate(instance=result, schema=manifest_tool["output_schema"])


def test_convert_ids_dispatches_and_returns_validated_envelope() -> None:
    mcp, _, idconv = _server()
    envelope = idconv.result

    result = _structured(
        asyncio.run(
            mcp.call_tool("convert_ids", {"ids": ["123"], "idtype": "pmid"})
        )
    )

    assert result == envelope.model_dump(mode="json")
    assert idconv.calls == [(["123"], "pmid")]

    registered = _registered_tools(mcp)["convert_ids"]
    manifest_tool = _manifest_tools()["convert_ids"]
    jsonschema.validate(instance=result, schema=registered.outputSchema)
    jsonschema.validate(instance=result, schema=manifest_tool["output_schema"])


def test_invalid_arguments_do_not_reach_adapters() -> None:
    mcp, pubmed, idconv = _server()

    with pytest.raises(ToolError):
        asyncio.run(mcp.call_tool("search_pubmed", {}))
    with pytest.raises(ToolError):
        asyncio.run(mcp.call_tool("convert_ids", {"ids": ["123"], "idtype": "bad"}))

    assert pubmed.search_calls == []
    assert pubmed.publication_calls == []
    assert idconv.calls == []
