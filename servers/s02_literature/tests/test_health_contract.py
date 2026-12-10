"""Contract tests for the S02 Literature `health` tool.

Covers the typed response model, the manifest output schema and the
FastMCP-registered tool schema. All tests are offline and make no network calls.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, cast

import jsonschema
import yaml
from mcp.types import Tool

from servers.s02_literature.schemas import (
    NO_HASH_WARNING,
    NO_SOURCE_WARNING,
    NOT_REPORTED,
    HealthEnvelope,
)
from servers.s02_literature.server import health, mcp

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


def _manifest_health_tool() -> dict[str, Any]:
    data = yaml.safe_load(MANIFEST_PATH.read_text(encoding="utf-8"))
    return next(tool for tool in data["tools"] if tool["name"] == "health")


def _registered_health_tool() -> Tool:
    tools = asyncio.run(mcp.list_tools())
    return next(tool for tool in tools if tool.name == "health")


def test_health_returns_typed_envelope() -> None:
    assert isinstance(health(), HealthEnvelope)


def test_health_response_structure_and_values() -> None:
    body = health().model_dump()

    assert set(body) == {"data", "provenance", "derivation", "warnings", "partial"}
    assert body["data"] == {"server": "s02_literature", "status": "healthy"}

    provenance = body["provenance"]
    assert set(provenance) == {
        "source_name",
        "source_record_id",
        "source_url",
        "retrieved_at",
        "source_updated_at",
        "license_class",
        "payload_sha256",
    }
    assert all(value == NOT_REPORTED for value in provenance.values())

    assert body["derivation"] == {
        "method": None,
        "inputs": [],
        "formula_ref": None,
        "confidence": None,
    }
    assert body["warnings"] == [NO_SOURCE_WARNING, NO_HASH_WARNING]
    assert body["partial"] is False


def test_health_response_validates_against_manifest_output_schema() -> None:
    tool = _manifest_health_tool()
    jsonschema.validate(instance=health().model_dump(), schema=tool["output_schema"])


def test_manifest_keeps_all_trd_tool_fields() -> None:
    assert set(_manifest_health_tool()) == set(TRD_TOOL_FIELDS)


def test_registered_tool_schema_and_call_tool() -> None:
    tool = _registered_health_tool()

    assert tool.inputSchema["type"] == "object"
    assert tool.inputSchema["properties"] == {}
    assert tool.outputSchema is not None

    result = cast(
        tuple[Any, dict[str, Any]],
        asyncio.run(mcp.call_tool("health", {})),
    )
    structured = result[1]

    # The generated schema uses $defs/$ref, so validate the response against
    # both schemas instead of asserting textual equality with the manifest.
    jsonschema.validate(instance=structured, schema=tool.outputSchema)
    jsonschema.validate(
        instance=structured, schema=_manifest_health_tool()["output_schema"]
    )
