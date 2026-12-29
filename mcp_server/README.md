# stock-radar-mcp v1.0.0

Strictly read-only MCP server exposing **stock-radar-dashboard (Minsik 100)** `data/cloud/` snapshots.
Zero trading, order placement, or write tools are included.

## 4 Read-Only Tools

1. **`get_market_status_and_sectors`** — Snapshot collection status, `USD/KRW` FX metadata, swing decision counts, file presence map, and per-sector averages/deepest drawdown.
2. **`get_ticker_snapshot`** — Single ticker lookup joining `indicators_latest.csv`, `paper_plan_swing_latest.json`, `bars_daily_snapshot.csv`, `research_snapshot.json`, and `filings_latest.csv` (supports `BRK.B` / `BRK-B` seamlessly).
3. **`get_ranked_tickers`** — Filtered ranking over `drawdown_52w_pct`, `vol_20d_ann_pct`, `vol_ratio_20d`, `daily_return_pct`, or `close` (`max_rows` clamped to `1..50`).
4. **`get_signals_and_filings_summary`** — Swing signals (`PLAN_BUY`, `CAPPED`, `BLOCKED`, `SKIP`, `NO_DATA`), `rule_comparison_latest.json` summary, latest SEC filings, and `morning_brief_latest.md` excerpt.

Every tool response includes `as_of_date`, `updated_at_kst`, `source_backend`, `data_caveats` (with investment-info disclaimer), and `truncated`.

## Environment Variables

- `STOCK_DATA_DIR`: Path to read-only `data/cloud/` directory (default in Docker: `/app/data/cloud`)
- `MCP_TRANSPORT`: `stdio` (default) or `streamable-http`
- `PORT`: HTTP port for `streamable-http` (default: `8080`)
- `MCP_AUTH_TOKEN`: Required bearer/query token when `MCP_TRANSPORT=streamable-http`
- `MCP_ALLOW_UNAUTHENTICATED`: Set to `1` only for local testing without a token

## Docker Build (repo root context)

```bash
docker build -f Dockerfile -t stock-radar-mcp:1.0.0 .
docker run --rm -p 8080:8080 -e MCP_AUTH_TOKEN="your-secret" stock-radar-mcp:1.0.0
```

- Health check (unauthenticated): `GET /health` → `{"status": "ok", "version": "1.0.0", "transport": "streamable-http"}`
- MCP endpoint (authenticated): `/mcp` with `Authorization: Bearer <token>` or `?token=<token>`
