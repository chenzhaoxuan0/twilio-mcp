"""MCP server entrypoint for Twilio."""

import os

from dedalus_mcp import MCPServer
from dedalus_mcp.server import TransportSecuritySettings

from twilio_tools import twilio_connections, twilio_tools


def create_server() -> MCPServer:
    """Create the Twilio MCP server."""
    return MCPServer(
        name="twilio-mcp",
        connections=twilio_connections,
        http_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
        streamable_http_stateless=True,
        authorization_server=os.getenv("DEDALUS_AS_URL", "https://as.dedaluslabs.ai"),
    )


async def main() -> None:
    """Start the Twilio MCP server."""
    server = create_server()
    server.collect(*twilio_tools)
    await server.serve(port=int(os.getenv("PORT", "8080")))
