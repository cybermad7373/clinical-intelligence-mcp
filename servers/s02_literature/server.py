"""S02 Literature MCP server.

MCP-0.2 scaffold: exposes only the health tool. PubMed integration is added in
the functional phase.
"""

from mcp.server.fastmcp import FastMCP

from servers.s02_literature.schemas import HealthEnvelope

SERVER_NAME = "s02_literature"

mcp = FastMCP(SERVER_NAME)


@mcp.tool()
def health() -> HealthEnvelope:
    """Return the server health status in the universal response envelope."""
    return HealthEnvelope.health_check()


def main() -> None:
    """Run the server over STDIO."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
