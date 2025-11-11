# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

AWS Athena MCP Server is a Model Context Protocol (MCP) server that provides a clean interface for executing SQL queries and discovering schemas in AWS Athena. Built with FastMCP (>=2.13.0) and boto3, it uses async/await throughout and includes comprehensive security validations.

**Important Notes**:
- Requires `fastmcp>=2.13.0` for compatibility with Pydantic 2.12+. Older versions (2.5.2) will fail with "cannot specify both default and default_factory" error.
- All status/debug output goes to stderr (not stdout) to avoid interfering with stdio MCP protocol communication.
- No emoji characters are used in output for Windows console compatibility.

## Development Commands

### Environment Setup
```bash
# Install in development mode
pip install -e ".[dev]"

# Set required environment variable
export ATHENA_S3_OUTPUT_LOCATION=s3://your-bucket/athena-results/
```

### Running the Server

**Local/stdio mode (default):**
```bash
# Run directly
python -m athena_mcp.server

# Or if installed
aws-athena-mcp
```

**Network mode (HTTP/SSE):**
```bash
# Run with SSE transport (recommended for network access)
export MCP_TRANSPORT=sse
export MCP_HOST=0.0.0.0    # Listen on all interfaces
export MCP_PORT=8000        # Port to listen on
aws-athena-mcp

# Or streamable-http transport
export MCP_TRANSPORT=streamable-http
export MCP_HOST=0.0.0.0
export MCP_PORT=8000
aws-athena-mcp
```

**Transport options:**
- `stdio` (default) - For local process communication (Claude Desktop)
- `sse` - Server-Sent Events over HTTP (recommended for network access)
- `streamable-http` - HTTP streaming protocol

### Testing
```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=athena_mcp

# Run tests in verbose mode
pytest -v

# Run specific test file
pytest tests/test_athena_client.py

# Run specific test
pytest tests/test_athena_client.py::TestQueryValidator::test_validate_query_success
```

### Code Quality
```bash
# Format code (line length: 100)
black src tests

# Sort imports
isort src tests

# Type checking
mypy src
```

## Architecture

### Core Components

**server.py** - Entry point that creates FastMCP server, initializes AthenaClient, and registers tools. All startup validation (config, AWS credentials) happens here.

**athena.py** - Main AWS Athena client wrapper with async/await. Contains:
- `AthenaClient`: Manages query execution, result polling, and timeouts
- `QueryValidator`: Security layer that validates queries and sanitizes identifiers to prevent SQL injection
- `AthenaError`: Custom exception with error codes and query execution IDs

**config.py** - Configuration management using environment variables. Validates S3 path format and AWS credentials on startup.

**models.py** - Pydantic models for type safety:
- `QueryRequest`, `QueryResult`, `QueryStatus` - Query-related models
- `TableInfo`, `DatabaseInfo` - Schema-related models
- `QueryState` - Enum for query execution states

**tools/** - MCP tool registration:
- `query.py`: Registers `run_query`, `get_status`, `get_result` tools
- `schema.py`: Registers `list_tables`, `describe_table` tools

### Query Execution Flow

1. Tool receives request → validates inputs
2. `QueryValidator` checks for SQL injection patterns and sanitizes identifiers
3. `AthenaClient.execute_query()` starts query via boto3
4. `_wait_for_completion()` polls query status with configurable timeout
5. If completed: returns `QueryResult` with columns and rows
6. If timeout: returns query execution ID for later retrieval
7. Tools format response as JSON string

### Security Model

**SQL Injection Prevention** (`QueryValidator` in athena.py:35-51):
- Blocks truly dangerous patterns: multi-statement DDL/DML injection, command execution
- **Does NOT block**: SQL comments, `information_schema`, `UNION` queries (all safe in read-only Athena context)
- Sanitizes database/table identifiers (alphanumeric + underscore/hyphen only)
- Enforces query size limit (100KB)
- All validation happens before AWS API calls

**Security Philosophy**: Since Athena is a read-only query service (no DDL/DML unless explicitly configured), the validator focuses on preventing multi-statement injection attacks rather than blocking legitimate SQL features like comments and metadata queries.

**AWS Credentials**: Never stored in code. Uses boto3's standard credential chain (environment variables, AWS CLI config, IAM roles, profiles).

## Configuration

All configuration via environment variables:

### Athena Configuration

| Variable | Required | Default | Purpose |
|----------|----------|---------|---------|
| `ATHENA_S3_OUTPUT_LOCATION` | Yes | - | S3 path for query results (must start with `s3://`) |
| `AWS_REGION` | No | `us-east-1` | AWS region |
| `ATHENA_WORKGROUP` | No | `None` | Athena workgroup name |
| `ATHENA_TIMEOUT_SECONDS` | No | `60` | Query timeout (min: 1) |

### Network Transport Configuration

| Variable | Required | Default | Purpose |
|----------|----------|---------|---------|
| `MCP_TRANSPORT` | No | `stdio` | Transport protocol: `stdio`, `sse`, or `streamable-http` |
| `MCP_HOST` | No | `0.0.0.0` | Host to bind to (only for `sse` or `streamable-http`) |
| `MCP_PORT` | No | `8000` | Port to listen on (only for `sse` or `streamable-http`) |

## Troubleshooting

### Claude Desktop Integration

**Viewing Server Logs**:
- All server output goes to stderr and appears in Claude Desktop's MCP server logs
- Log location varies by OS - check Claude Desktop settings/developer tools

**Common Issues**:

1. **UnicodeEncodeError on Windows**: Fixed in current version - server uses ASCII-only output
2. **Server exits immediately**: Check stderr output in Claude Desktop logs for configuration errors
3. **"Server transport closed unexpectedly"**: Usually means the process crashed - check logs for Python errors
4. **AWS credential errors**: Ensure AWS credentials are configured (aws configure, env vars, or IAM roles)

**Testing Locally Before Claude Desktop**:
```bash
# Test the server runs without errors
export ATHENA_S3_OUTPUT_LOCATION=s3://test-bucket/results/
python -m athena_mcp.server

# Should see:
# [INFO] Starting AWS Athena MCP Server...
# [OK] Configuration loaded...
# [OK] AWS credentials validated
# [OK] MCP server created with tools...
# [INFO] Running MCP server with stdio transport
```

## Testing Approach

Tests use mocking (unittest.mock, moto) to avoid AWS API calls. The test suite validates:
- Query validation and SQL injection prevention
- Configuration loading and validation
- Query execution flow including timeouts
- Error handling and error response formats

## MCP Tools

The server exposes 5 tools:

**Query Tools**:
- `run_query(database, query, max_rows=1000)` - Execute SQL, returns results or execution ID
- `get_status(query_execution_id)` - Check query state
- `get_result(query_execution_id, max_rows=1000)` - Retrieve results for completed queries

**Schema Tools**:
- `list_tables(database)` - List all tables in database
- `describe_table(database, table_name)` - Get table schema (columns, types, comments)

All tools return JSON strings with either results or error objects containing `error`, `code`, and optionally `query_execution_id`.

## Important Patterns

### Async/Await Everywhere
All client methods and tools are async. Use `await` for boto3 calls wrapped in asyncio context. The `_wait_for_completion()` method uses `asyncio.sleep(1)` for polling.

### Error Handling
- Custom `AthenaError` exception includes error code and query execution ID
- Tools catch exceptions and return JSON error responses (never raise)
- All errors logged with appropriate severity

### Type Safety
- Full type hints throughout (mypy strict mode)
- Pydantic models for validation
- Use `.dict()` to convert Pydantic models to dicts for JSON serialization

## Common Modifications

### Adding a New Tool
1. Create tool function in `src/athena_mcp/tools/query.py` or `schema.py`
2. Use decorator: `@mcp.tool()`
3. Add docstring (becomes tool description)
4. Return JSON string (use `json.dumps()`)
5. Wrap in try/except returning JSON error on failure
6. Import and call registration function in `server.py:42-43`

### Modifying Security Rules
Edit `QueryValidator.DANGEROUS_PATTERNS` in `athena.py:40-45`. Use regex patterns with `re.IGNORECASE | re.DOTALL` flags.

**Current blocked patterns**:
- Multi-statement DDL/DML: `;\s*(drop|delete|truncate|alter|create|insert|update)\s+`
- Command execution attempts: `xp_cmdshell`, `sp_executesql`, `exec\s*\(`

**Intentionally NOT blocked** (safe in Athena's read-only context):
- SQL comments (`--` and `/* */`)
- `information_schema` metadata queries
- `UNION` operations
- System tables (not applicable to Athena)

### Changing Timeout Behavior
Modify `_wait_for_completion()` in `athena.py:325-367`. Current implementation: 1-second polling interval, returns False on timeout.

## Network Deployment

### Running Over Network

The server supports network access via SSE or streamable-http transports. Configuration is done via environment variables:

```bash
export MCP_TRANSPORT=sse          # or streamable-http
export MCP_HOST=0.0.0.0            # Listen on all interfaces
export MCP_PORT=8000               # Port to listen on
aws-athena-mcp
```

See `examples/network_deployment.sh` for a complete example.

### Security Considerations for Network Deployment

**Important**: When running over network, the server does NOT include authentication/authorization by default. Consider:

1. **Network Security**:
   - Use a reverse proxy (nginx, Caddy) with TLS
   - Implement authentication at the proxy level
   - Use VPN or private networks
   - Firewall rules to restrict access

2. **Production Deployment**:
   - Never expose directly to public internet
   - Use HTTPS/TLS for all connections
   - Implement rate limiting
   - Monitor query execution and costs
   - Use IAM roles instead of access keys

3. **Container/Docker Deployment**:
   ```dockerfile
   # Example Dockerfile
   FROM python:3.11-slim
   RUN pip install aws-athena-mcp
   ENV MCP_TRANSPORT=sse
   ENV MCP_HOST=0.0.0.0
   ENV MCP_PORT=8000
   EXPOSE 8000
   CMD ["aws-athena-mcp"]
   ```

### Client Connection

When running with network transport, clients connect via HTTP:
- SSE endpoint: `http://localhost:8000` (or configured host:port)
- The MCP protocol runs over SSE (Server-Sent Events)
- Clients must support MCP over HTTP/SSE transport
