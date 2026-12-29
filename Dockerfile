# Build context: repository root (stock-radar-dashboard)
#   docker build -f Dockerfile -t stock-radar-mcp:1.0.1 .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    MCP_TRANSPORT=streamable-http \
    PORT=8080 \
    STOCK_DATA_DIR=/app/data/cloud

RUN groupadd --system mcp && useradd --system --gid mcp --create-home mcpuser

WORKDIR /app

# Copy isolated MCP server package, read-only cloud snapshot, and sector/ticker metadata
COPY mcp_server/ /app/mcp_server/
COPY data/cloud/ /app/data/cloud/
COPY config/ /app/config/

# Install runtime dependencies explicitly (never rely on hatchling console script)
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir \
        "fastmcp>=2.0" \
        "pydantic>=2" \
        "pandas>=2" \
        "pyarrow>=15" \
        "starlette>=0.38" \
        "uvicorn>=0.30" \
    && chown -R mcpuser:mcp /app/mcp_server \
    && chmod -R a+rX /app/mcp_server \
    && chmod -R a+rX,a-w /app/data/cloud \
    && chmod -R a+rX,a-w /app/config

USER mcpuser

EXPOSE 8080

CMD ["python", "-m", "mcp_server.server"]
