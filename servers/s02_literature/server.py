"""S02 Literature MCP server.

MCP-0.2 scaffold: exposes only the health tool. PubMed integration is added in
the functional phase.
"""

from typing import Any

from mcp.server.fastmcp import FastMCP

SERVER_NAME = "s02_literature"

mcp = FastMCP(SERVER_NAME)


@mcp.tool()
def health() -> dict[str, Any]:
    """Return the server health status in the universal response envelope."""
    return {
        "data": {
            "server": SERVER_NAME,
            "status": "healthy",
        },
        "provenance": {
            "source_name": "",
            "source_record_id": "",
            "source_url": "",
            "retrieved_at": "",
            "source_updated_at": "",
            "license_class": "",
            "payload_sha256": "",
        },
        "derivation": {
            "method": None,
            "inputs": [],
            "formula_ref": None,
            "confidence": None,
        },
        "warnings": [],
        "partial": False,
    }


def main() -> None:
    """Run the server over STDIO."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
