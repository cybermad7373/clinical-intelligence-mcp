"""Process-level smoke test for the S02 Literature FastMCP server.

The in-process contract tests in ``test_health_contract.py`` already cover the
typed envelope, the manifest and FastMCP registration. They do not start the
real ``python -m servers.s02_literature.server`` process. This test performs an
MCP initialize / list_tools / health handshake over STDIO to prove the server
starts, advertises all registered tools and serves ``health`` (MCP-1.4).

No network calls are made and no credentials are read.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Any, cast

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

REPO_ROOT = Path(__file__).resolve().parents[3]
START_TIMEOUT_SECONDS = 30.0
ENVELOPE_KEYS = {"data", "provenance", "derivation", "warnings", "partial"}


async def _exercise_server() -> tuple[str, list[str], bool, dict[str, Any]]:
    parameters = StdioServerParameters(
        command=sys.executable,
        args=["-m", "servers.s02_literature.server"],
        cwd=REPO_ROOT,
    )

    async with stdio_client(parameters) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            initialised = await session.initialize()
            tools = await session.list_tools()
            result = await session.call_tool("health", {})

            return (
                initialised.serverInfo.name,
                [tool.name for tool in tools.tools],
                result.isError,
                cast(dict[str, Any], result.structuredContent or {}),
            )


def test_server_process_starts_and_health_tool_works_over_stdio() -> None:
    server_name, tool_names, is_error, body = asyncio.run(
        asyncio.wait_for(_exercise_server(), timeout=START_TIMEOUT_SECONDS)
    )

    assert server_name == "s02_literature"
    assert set(tool_names) == {
        "health",
        "search_pubmed",
        "get_publication",
        "convert_ids",
    }
    assert is_error is False

    assert set(body) == ENVELOPE_KEYS
    assert body["data"] == {"server": "s02_literature", "status": "healthy"}
    assert body["partial"] is False
