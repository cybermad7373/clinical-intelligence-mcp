"""S02 Literature MCP server.

Exposes the scaffold health tool and the MCP-2.3 PubMed/PMC source tools.
"""

from mcp.server.fastmcp import FastMCP

from servers.s02_literature.schemas import HealthEnvelope
from servers.s02_literature.tools import register_publication_tools

SERVER_NAME = "s02_literature"

mcp = FastMCP(SERVER_NAME)


@mcp.tool()
def health() -> HealthEnvelope:
    """Return the server health status in the universal response envelope."""
    return HealthEnvelope.health_check()


register_publication_tools(mcp)


def main() -> None:
    """Run the server over STDIO."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
