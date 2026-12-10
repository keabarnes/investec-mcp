"""
MCP server for integrating Investec Banking API into AI agents.
"""
from mcp.server.mcpserver import MCPServer, Context
from mcp.server.transport_security import TransportSecuritySettings
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from dataclasses import dataclass
from dotenv import load_dotenv
import asyncio
import os
import sys

from utils import get_investec_api_client
from tools import register_all_tools
from access import access_level_from_env
from auth import BearerAuth, auth_token_from_env, require_token_beyond_localhost

load_dotenv()

# Create a dataclass for our application context
@dataclass
class InvestecContext:
    """Context for the Investec API MCP server."""
    investec_client: object  # Will be replaced with actual client type

@asynccontextmanager
async def investec_lifespan(server: MCPServer) -> AsyncIterator[InvestecContext]:
    """
    Manages the Investec API client lifecycle.
    
    Args:
        server: The FastMCP server instance
        
    Yields:
        InvestecContext: The context containing the Investec client
    """
    # Create and return the Investec client with the helper function in utils.py
    investec_client = get_investec_api_client()
    
    try:
        yield InvestecContext(investec_client=investec_client)
    finally:
        # No explicit cleanup needed for the client
        pass

# Initialize the MCP server with the Investec client as context
mcp = MCPServer(
    "investec-mcp",
    description="MCP server for Investec Banking API integration",
    lifespan=investec_lifespan,
)


def transport_security() -> TransportSecuritySettings | None:
    """Host names to accept besides localhost, e.g. the name a reverse proxy serves.

    Without ALLOWED_HOSTS the SDK default applies: when bound to loopback, only
    requests addressed to localhost are accepted (DNS rebinding protection).
    """
    extra = [name.strip() for name in os.getenv("ALLOWED_HOSTS", "").split(",") if name.strip()]
    if not extra:
        return None
    hosts = ["127.0.0.1", "localhost", "[::1]", *extra]
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=hosts + [f"{host}:*" for host in hosts],
    )

async def main():
    """
    Main entry point for the MCP server.
    
    Registers all tools and starts the server with the configured transport.
    """
    # Register the tools allowed at the configured access level
    access_level = access_level_from_env()
    await register_all_tools(mcp, access_level)
    print(f"investec-mcp: access level {access_level.name.lower()}", file=sys.stderr)
    
    # Run the server with the configured transport
    transport = os.getenv("TRANSPORT", "sse")
    host = os.getenv("HOST") or "127.0.0.1"
    port = int(os.getenv("PORT") or "8050")
    security = transport_security()
    if transport in ("sse", "streamable-http"):
        token = auth_token_from_env()
        require_token_beyond_localhost(host, token)
        app = http_app(transport, host, security)
        if token:
            app = BearerAuth(app, token)
        await serve(app, host, port)
    else:
        # Run the MCP server with stdio transport
        await mcp.run_stdio_async()


def http_app(transport: str, host: str, security: TransportSecuritySettings | None):
    """The Starlette app for an HTTP transport: SSE, or Streamable HTTP served at /mcp."""
    if transport == "sse":
        return mcp.sse_app(host=host, transport_security=security)
    return mcp.streamable_http_app(host=host, transport_security=security)


async def serve(app, host: str, port: int) -> None:
    """Serve app with uvicorn, as the SDK's run_*_async helpers do."""
    import uvicorn

    config = uvicorn.Config(app, host=host, port=port, log_level=mcp.settings.log_level.lower())
    await uvicorn.Server(config).serve()


if __name__ == "__main__":
    asyncio.run(main())
