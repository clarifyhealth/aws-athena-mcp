"""
AWS Athena MCP Server.

Simple, clean MCP server for AWS Athena integration.
"""

import os
import sys

from fastmcp import FastMCP

from .athena import AthenaClient
from .config import Config
from .tools import register_query_tools, register_schema_tools


def create_server() -> FastMCP:
    """Create and configure the AWS Athena MCP server."""

    # Load configuration
    try:
        config = Config.from_env()
        print(f"[OK] Configuration loaded: {config}", file=sys.stderr)
    except ValueError as e:
        print(f"[ERROR] Configuration error: {e}", file=sys.stderr)
        sys.exit(1)

    # Validate AWS credentials
    try:
        config.validate_aws_credentials()
        print("[OK] AWS credentials validated", file=sys.stderr)
    except ValueError as e:
        print(f"[ERROR] AWS credentials error: {e}", file=sys.stderr)
        sys.exit(1)

    # Create MCP server
    mcp: FastMCP = FastMCP(name="aws-athena-mcp", version="1.1.0")

    # Create Athena client
    athena_client = AthenaClient(config)

    # Register tools
    register_query_tools(mcp, athena_client)
    register_schema_tools(mcp, athena_client)

    print("[OK] MCP server created with tools:", file=sys.stderr)
    print("  - run_query - Execute SQL queries", file=sys.stderr)
    print("  - get_status - Check query status", file=sys.stderr)
    print("  - get_result - Get query results", file=sys.stderr)
    print("  - list_tables - List database tables", file=sys.stderr)
    print("  - describe_table - Get table schema", file=sys.stderr)

    return mcp


def main() -> None:
    """Main entry point for the server."""
    print("[INFO] Starting AWS Athena MCP Server...", file=sys.stderr)

    # Create server
    mcp = create_server()

    # Get transport configuration from environment
    transport = os.getenv("MCP_TRANSPORT", "stdio").lower()

    # Run server with configured transport
    if transport == "stdio":
        print("[INFO] Running MCP server with stdio transport", file=sys.stderr)
        mcp.run(transport="stdio")
    elif transport == "sse":
        # Get host and port from environment
        host = os.getenv("MCP_HOST", "0.0.0.0")
        port = int(os.getenv("MCP_PORT", "8000"))
        print(f"[INFO] Running MCP server with SSE transport on {host}:{port}", file=sys.stderr)
        mcp.run(transport="sse", host=host, port=port)
    elif transport == "streamable-http":
        # Get host and port from environment
        host = os.getenv("MCP_HOST", "0.0.0.0")
        port = int(os.getenv("MCP_PORT", "8000"))
        print(f"[INFO] Running MCP server with streamable-http transport on {host}:{port}", file=sys.stderr)
        mcp.run(transport="streamable-http", host=host, port=port)
    else:
        print(f"[ERROR] Unsupported transport: {transport}", file=sys.stderr)
        print("   Supported transports: stdio, sse, streamable-http", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
