"""FastMCP entrypoint for stock-radar-mcp v1.0.0 (strictly 4 read-only tools).

Supports dual transport via ``MCP_TRANSPORT``:
  - ``stdio`` (default): local stdio MCP transport.
  - ``streamable-http``: serves MCP at ``/mcp`` (protected by ``MCP_AUTH_TOKEN``)
    and an unauthenticated ``GET /health`` endpoint on ``0.0.0.0:$PORT`` (default 8080).

Security lessons reused from ``school-meal-scm-mcp v3.3.1``:
  - Fail closed when ``MCP_TRANSPORT=streamable-http`` and ``MCP_AUTH_TOKEN`` is unset
    (unless ``MCP_ALLOW_UNAUTHENTICATED=1`` is explicitly set for local testing).
  - Constant-time token verification via ``hmac.compare_digest``.
  - Accepts ``Authorization: Bearer <token>`` or ``?token=<token>``.
  - Never logs or exposes ``MCP_AUTH_TOKEN``.
"""
from __future__ import annotations

import hmac
import json
import os
from typing import Any, Callable
from urllib.parse import parse_qs

from . import __version__
from .loader import StockSnapshotLoader
from .tools import (
    DEFAULT_BARS_LIMIT,
    DEFAULT_MAX_ROWS,
    get_market_status_and_sectors as _get_market_status_and_sectors,
    get_ranked_tickers as _get_ranked_tickers,
    get_signals_and_filings_summary as _get_signals_and_filings_summary,
    get_ticker_snapshot as _get_ticker_snapshot,
)

SERVER_NAME = "stock-radar-mcp"
SERVER_VERSION = __version__
SUPPORTED_TRANSPORTS: tuple[str, ...] = ("stdio", "streamable-http")

REGISTERED_TOOL_NAMES: tuple[str, ...] = (
    "get_market_status_and_sectors",
    "get_ticker_snapshot",
    "get_ranked_tickers",
    "get_signals_and_filings_summary",
)


def mask_secret(text: str, secret: str | None) -> str:
    """Mask secret substrings if they ever appear in an exception message."""
    if not text or not secret:
        return text
    token = str(secret).strip()
    if not token:
        return text
    return text.replace(token, "[REDACTED]")


class _FallbackMCP:
    """Minimal pure-Python stand-in for FastMCP used only when fastmcp is absent."""

    def __init__(self, name: str) -> None:
        self.name = name
        self._tools: dict[str, Callable[..., Any]] = {}

    def tool(self, name: str | None = None, description: str | None = None) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        def _decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
            tool_name = name or fn.__name__
            self._tools[tool_name] = fn
            return fn

        return _decorator

    def run(self, *args: Any, **kwargs: Any) -> None:
        raise RuntimeError(
            "fastmcp is not installed. Install dependencies with "
            "`pip install ./mcp_server` before starting the MCP server."
        )


try:
    from fastmcp import FastMCP  # type: ignore

    USING_FASTMCP = True
    mcp: Any = FastMCP(SERVER_NAME)
except ImportError:
    USING_FASTMCP = False
    mcp = _FallbackMCP(SERVER_NAME)

_LOCAL_REGISTRY: dict[str, Callable[..., Any]] = {}


def _register_readonly(fn: Callable[..., Any]) -> Callable[..., Any]:
    _LOCAL_REGISTRY[fn.__name__] = fn
    return mcp.tool(name=fn.__name__, description=(fn.__doc__ or "").strip())(fn)


@_register_readonly
def get_market_status_and_sectors(
    include_sectors: bool = True,
    sector: str | None = None,
) -> dict[str, Any]:
    """스냅샷 수집 상태, USD/KRW 환율, 판정 분포, 섹터별 요약 조회 (읽기 전용)."""
    return _get_market_status_and_sectors(
        include_sectors=include_sectors,
        sector=sector,
        loader=StockSnapshotLoader(),
    )


@_register_readonly
def get_ticker_snapshot(
    symbol: str,
    bars_limit: int = DEFAULT_BARS_LIMIT,
    include_research: bool = True,
    include_filings: bool = True,
) -> dict[str, Any]:
    """단일 티커의 지표·스윙 판정·최근 일봉·리서치·SEC 공시 스냅샷 조회 (읽기 전용)."""
    return _get_ticker_snapshot(
        symbol=symbol,
        bars_limit=bars_limit,
        include_research=include_research,
        include_filings=include_filings,
        loader=StockSnapshotLoader(),
    )


@_register_readonly
def get_ranked_tickers(
    sort_by: str = "drawdown_52w_pct",
    ascending: bool | None = None,
    decision: str | None = None,
    sector: str | None = None,
    max_drawdown_pct: float | None = None,
    min_vol_20d_ann_pct: float | None = None,
    min_vol_ratio_20d: float | None = None,
    max_rows: int = DEFAULT_MAX_ROWS,
) -> dict[str, Any]:
    """지표·판정·섹터 조건 기반 종목 랭킹/필터 조회 (max_rows 1..50 제한, 읽기 전용)."""
    return _get_ranked_tickers(
        sort_by=sort_by,
        ascending=ascending,
        decision=decision,
        sector=sector,
        max_drawdown_pct=max_drawdown_pct,
        min_vol_20d_ann_pct=min_vol_20d_ann_pct,
        min_vol_ratio_20d=min_vol_ratio_20d,
        max_rows=max_rows,
        loader=StockSnapshotLoader(),
    )


@_register_readonly
def get_signals_and_filings_summary(
    decision_filter: str | None = None,
    include_recent_filings: bool = True,
    include_brief_excerpt: bool = True,
    max_rows: int = DEFAULT_MAX_ROWS,
) -> dict[str, Any]:
    """스윙 판정(PLAN_BUY/CAPPED)·전략 비교·최신 SEC 공시·데일리 브리핑 요약 조회 (읽기 전용)."""
    return _get_signals_and_filings_summary(
        decision_filter=decision_filter,
        include_recent_filings=include_recent_filings,
        include_brief_excerpt=include_brief_excerpt,
        max_rows=max_rows,
        loader=StockSnapshotLoader(),
    )


def list_registered_tool_names() -> list[str]:
    """Return sorted list of tool names registered on this MCP server."""
    return sorted(_LOCAL_REGISTRY.keys())


def resolve_transport(transport: str | None = None) -> str:
    """Resolve and validate ``MCP_TRANSPORT`` (defaults to ``stdio``)."""
    raw = transport if transport is not None else os.getenv("MCP_TRANSPORT", "stdio")
    norm = str(raw or "stdio").strip().lower()
    if norm not in SUPPORTED_TRANSPORTS:
        raise ValueError(
            f"Unsupported MCP_TRANSPORT={norm!r}. Supported values: {', '.join(SUPPORTED_TRANSPORTS)}."
        )
    return norm


def _is_truthy(val: str | None) -> bool:
    return str(val or "").strip().lower() in ("1", "true", "yes", "on")


def ensure_http_auth_config(auth_token: str | None, *, allow_unauthenticated: bool = False) -> None:
    """Fail closed when ``streamable-http`` starts without ``MCP_AUTH_TOKEN``."""
    if auth_token and str(auth_token).strip():
        return
    if allow_unauthenticated:
        return
    raise RuntimeError(
        "MCP_AUTH_TOKEN is required when MCP_TRANSPORT=streamable-http "
        "(원격 HTTP 모드는 보안상 MCP_AUTH_TOKEN 없이는 기동하지 않습니다). "
        "Set MCP_AUTH_TOKEN or explicitly set MCP_ALLOW_UNAUTHENTICATED=1 for local testing only."
    )


def is_token_valid(provided: str | None, expected: str) -> bool:
    """Constant-time token verification via ``hmac.compare_digest``."""
    if not provided or not expected:
        return False
    return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))


def _extract_token_from_scope(scope: dict[str, Any]) -> str | None:
    """Extract token from ``Authorization: Bearer <token>`` header or ``?token=<token>`` query."""
    headers = scope.get("headers") or []
    for raw_k, raw_v in headers:
        if raw_k.lower() == b"authorization":
            auth_val = raw_v.decode("latin-1").strip()
            if auth_val.lower().startswith("bearer "):
                token = auth_val[7:].strip()
                if token:
                    return token
    raw_qs = scope.get("query_string") or b""
    if raw_qs:
        parsed = parse_qs(raw_qs.decode("latin-1"), keep_blank_values=False)
        vals = parsed.get("token")
        if vals and vals[0].strip():
            return vals[0].strip()
    return None


async def _send_json(send: Callable[..., Any], status_code: int, payload: dict[str, Any]) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": status_code,
            "headers": [
                (b"content-type", b"application/json; charset=utf-8"),
                (b"content-length", str(len(body)).encode("ascii")),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


class _MCPAuthASGIApp:
    """Pure ASGI wrapper protecting ``/mcp`` with constant-time auth while keeping ``GET /health`` open."""

    def __init__(self, inner_app: Any, *, auth_token: str | None) -> None:
        self._inner = inner_app
        self._auth_token = str(auth_token).strip() if auth_token else None

    async def __call__(self, scope: dict[str, Any], receive: Callable[..., Any], send: Callable[..., Any]) -> None:
        if scope.get("type") != "http":
            await self._inner(scope, receive, send)
            return

        path = str(scope.get("path") or "")
        method = str(scope.get("method") or "GET").upper()

        if path == "/health" and method == "GET":
            await _send_json(
                send,
                200,
                {
                    "status": "ok",
                    "version": SERVER_VERSION,
                    "transport": "streamable-http",
                },
            )
            return

        if (path == "/mcp" or path.startswith("/mcp/")) and self._auth_token:
            provided = _extract_token_from_scope(scope)
            if not is_token_valid(provided, self._auth_token):
                await _send_json(
                    send,
                    401,
                    {
                        "status": "unauthorized",
                        "message": "유효한 인증 토큰(Authorization: Bearer <token> 또는 ?token=<token>)이 필요합니다.",
                    },
                )
                return

        try:
            await self._inner(scope, receive, send)
        except Exception as exc:  # pragma: no cover - defensive secret masking
            safe_msg = mask_secret(str(exc), self._auth_token)
            await _send_json(
                send,
                500,
                {"status": "error", "message": safe_msg},
            )


def _create_default_mcp_http_app() -> Any:
    if not USING_FASTMCP:
        raise RuntimeError(
            "fastmcp is not installed. Install dependencies with "
            "`pip install ./mcp_server` before starting streamable-http mode."
        )
    if hasattr(mcp, "http_app"):
        return mcp.http_app(path="/mcp")
    if hasattr(mcp, "streamable_http_app"):
        return mcp.streamable_http_app()
    raise RuntimeError("Installed fastmcp version does not expose http_app() or streamable_http_app().")


def build_http_app(
    mcp_app: Any | None = None,
    *,
    auth_token: str | None = None,
    allow_unauthenticated: bool | None = None,
) -> Any:
    """Build the ASGI application for ``MCP_TRANSPORT=streamable-http``."""
    resolved_token = auth_token if auth_token is not None else os.getenv("MCP_AUTH_TOKEN", "").strip() or None
    resolved_allow = (
        bool(allow_unauthenticated)
        if allow_unauthenticated is not None
        else _is_truthy(os.getenv("MCP_ALLOW_UNAUTHENTICATED"))
    )
    ensure_http_auth_config(resolved_token, allow_unauthenticated=resolved_allow)
    inner = mcp_app if mcp_app is not None else _create_default_mcp_http_app()
    return _MCPAuthASGIApp(inner, auth_token=resolved_token)


def main() -> None:
    transport = resolve_transport()
    if transport == "stdio":
        mcp.run()
        return

    import uvicorn  # type: ignore

    app = build_http_app()
    port = int(os.getenv("PORT", "8080"))
    uvicorn.run(app, host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
