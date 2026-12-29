"""Unit tests for stock-radar-mcp v1.0.0 (4 read-only tools + dual-transport auth)."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from mcp_server.loader import StockSnapshotLoader
from mcp_server.server import (
    REGISTERED_TOOL_NAMES,
    SERVER_VERSION,
    build_http_app,
    list_registered_tool_names,
    mask_secret,
    resolve_transport,
)
from mcp_server.tools import (
    get_market_status_and_sectors,
    get_ranked_tickers,
    get_signals_and_filings_summary,
    get_ticker_snapshot,
)

REQUIRED_ENVELOPE_KEYS = {
    "as_of_date",
    "updated_at_kst",
    "source_backend",
    "data_caveats",
    "truncated",
}


def _seed_snapshot(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    cloud = repo / "data" / "cloud"
    cfg = repo / "config"
    cloud.mkdir(parents=True)
    cfg.mkdir(parents=True)

    (cloud / "snapshot_meta.json").write_text(
        json.dumps(
            {
                "as_of_date": "2026-12-26",
                "generated_at_kst": "2026-12-27 07:35 KST",
                "ticker_count": 4,
                "bar_rows": 8,
                "filings_rows": 2,
                "source": "github-actions",
                "usd_krw": 1412.5,
                "fx_date": "2026-12-26",
                "fx_source": "frankfurter",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (cloud / "last_run_status.json").write_text(
        json.dumps({"overall_status": "OK", "finished_at_utc": "2026-12-26T22:35:00Z"}),
        encoding="utf-8",
    )
    (cloud / "indicators_latest.csv").write_text(
        "\n".join(
            [
                "symbol,close,daily_return_pct,vol_20d_ann_pct,vol_ratio_20d,drawdown_52w_pct,bars_count",
                "MSFT,410.25,-1.25,22.4,1.15,-16.8,252",
                "ADBE,455.10,0.80,31.2,1.65,-24.5,252",
                "BRK.B,472.00,0.35,14.1,0.92,-4.2,252",
                "XOM,112.40,-0.50,19.8,1.08,-11.0,252",
            ]
        )
        + "\n",
        encoding="utf-8-sig",
    )
    (cloud / "bars_daily_snapshot.csv").write_text(
        "\n".join(
            [
                "symbol,date,open,high,low,close,volume",
                "MSFT,2026-12-24,412.0,418.0,409.0,415.4,15000000",
                "MSFT,2026-12-26,414.0,416.0,408.0,410.25,18000000",
                "BRK.B,2026-12-24,470.0,473.0,468.0,470.35,3200000",
                "BRK.B,2026-12-26,471.0,475.0,469.5,472.00,3100000",
            ]
        )
        + "\n",
        encoding="utf-8-sig",
    )
    (cloud / "paper_plan_swing_latest.json").write_text(
        json.dumps(
            {
                "evaluations": [
                    {
                        "symbol": "ADBE",
                        "decision": "PLAN_BUY",
                        "close": 455.10,
                        "drawdown_52w_pct": -24.5,
                        "reason": "기본형 기준 충족 (52주 -24.5% ≤ -15%)",
                    },
                    {
                        "symbol": "MSFT",
                        "decision": "CAPPED",
                        "close": 410.25,
                        "drawdown_52w_pct": -16.8,
                        "reason": "기준 충족 · 일일 상한(1건) 보류",
                    },
                    {
                        "symbol": "XOM",
                        "decision": "SKIP",
                        "close": 112.40,
                        "drawdown_52w_pct": -11.0,
                        "reason": "기본형 기준 미충족",
                    },
                    {
                        "symbol": "BRK.B",
                        "decision": "SKIP",
                        "close": 472.00,
                        "drawdown_52w_pct": -4.2,
                        "reason": "기본형 기준 미충족",
                    },
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (cloud / "rule_comparison_latest.json").write_text(
        json.dumps(
            {
                "conservative": {"max_drawdown_52w_pct": -20.0, "buy_count": 1},
                "baseline": {"max_drawdown_52w_pct": -15.0, "buy_count": 2},
            }
        ),
        encoding="utf-8",
    )
    (cloud / "filings_latest.csv").write_text(
        "\n".join(
            [
                "symbol,entity_type,form,filing_date,report_date,primary_doc,sec_url,items",
                "MSFT,company,8-K,2026-12-23,2026-12-23,msft-8k.htm,https://www.sec.gov/example/msft,5.02",
                "ADBE,company,10-K,2026-12-20,2026-11-30,adbe-10k.htm,https://www.sec.gov/example/adbe,",
            ]
        )
        + "\n",
        encoding="utf-8-sig",
    )
    (cloud / "morning_brief_latest.md").write_text(
        "# 일일 스윙 브리핑\n" + ("샘플 브리핑 본문입니다. " * 90),
        encoding="utf-8",
    )
    (cloud / "research_snapshot.json").write_text(
        json.dumps(
            {
                "generated_at_utc": "2026-12-26T23:00:00Z",
                "source": "yfinance",
                "symbol_count": 2,
                "target_count": 4,
                "symbols": {
                    "MSFT": {
                        "analystBuy": 40,
                        "analystHold": 5,
                        "analystSell": 1,
                        "analystTotal": 46,
                        "analystBuyPct": 87.0,
                        "targetMean": 500.0,
                        "trailingPE": 32.1,
                        "forwardPE": 27.4,
                        "beta": 0.91,
                        "shortPercentOfFloat": 0.008,
                        "earningsSurprises": [{"date": "2026-10-28", "surprisePct": 4.2}],
                        "news": [{"title": "MSFT cloud update", "publisher": "Reuters", "link": "https://example.com/1", "published": "2026-12-26"}],
                    },
                    "BRK.B": {
                        "analystBuy": 5,
                        "analystHold": 3,
                        "analystSell": 0,
                        "analystTotal": 8,
                        "beta": 0.85,
                    },
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (cfg / "tickers_swing.json").write_text(
        json.dumps(
            {
                "tickers": [
                    {"symbol": "MSFT", "name_ko": "마이크로소프트", "sector": "빅테크·소프트웨어", "role": "swing"},
                    {"symbol": "ADBE", "name_ko": "어도비", "sector": "빅테크·소프트웨어", "role": "swing"},
                    {"symbol": "BRK.B", "name_ko": "버크셔 해서웨이 B", "sector": "금융·결제", "role": "swing"},
                    {"symbol": "XOM", "name_ko": "엑손모빌", "sector": "에너지·원자재·유틸", "role": "swing"},
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return cloud


def _assert_envelope(resp: dict[str, Any]) -> None:
    assert REQUIRED_ENVELOPE_KEYS.issubset(resp.keys())
    assert resp["as_of_date"] == "2026-12-26"
    assert resp["updated_at_kst"] == "2026-12-27 07:35 KST"
    assert isinstance(resp["data_caveats"], list) and len(resp["data_caveats"]) >= 1
    assert any("투자 정보" in c for c in resp["data_caveats"])
    assert isinstance(resp["truncated"], bool)


def _run_asgi(
    app: Any,
    method: str,
    path: str,
    *,
    headers: list[tuple[bytes, bytes]] | None = None,
    query_string: bytes = b"",
) -> tuple[int, dict[str, Any]]:
    messages: list[dict[str, Any]] = []

    async def _invoke() -> None:
        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": path,
            "raw_path": path.encode("ascii"),
            "query_string": query_string,
            "headers": headers or [],
        }

        async def _receive() -> dict[str, Any]:
            return {"type": "http.request", "body": b"", "more_body": False}

        async def _send(msg: dict[str, Any]) -> None:
            messages.append(msg)

        await app(scope, _receive, _send)

    asyncio.run(_invoke())
    status = next(m["status"] for m in messages if m["type"] == "http.response.start")
    body = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
    return status, json.loads(body.decode("utf-8"))


async def _dummy_mcp_app(scope: dict[str, Any], receive: Any, send: Any) -> None:
    payload = json.dumps({"status": "mcp_ok"}).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": 200,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(payload)).encode("ascii")),
            ],
        }
    )
    await send({"type": "http.response.body", "body": payload})


def test_registered_tools_strictly_four_readonly() -> None:
    names = list_registered_tool_names()
    assert len(names) == 4
    assert set(names) == set(REGISTERED_TOOL_NAMES)


def test_market_status_and_sectors(tmp_path: Path) -> None:
    cloud = _seed_snapshot(tmp_path)
    loader = StockSnapshotLoader(cloud)
    resp = get_market_status_and_sectors(loader=loader)
    _assert_envelope(resp)
    assert resp["overall_status"] == "OK"
    assert resp["ticker_count"] == 4
    assert resp["usd_krw"] == 1412.5
    assert resp["decision_counts"]["PLAN_BUY"] == 1
    assert resp["decision_counts"]["CAPPED"] == 1
    assert resp["decision_counts"]["SKIP"] == 2
    assert resp["research_symbol_count"] == 2
    assert len(resp["sectors"]) == 3
    assert resp["sectors"][0]["sector"] == "빅테크·소프트웨어"
    assert resp["sectors"][0]["deepest_symbol"] == "ADBE"

    filtered = get_market_status_and_sectors(sector="금융·결제", loader=loader)
    assert len(filtered["sectors"]) == 1
    assert filtered["sectors"][0]["sector"] == "금융·결제"


def test_ticker_snapshot_lookup_and_dot_hyphen_alias(tmp_path: Path) -> None:
    cloud = _seed_snapshot(tmp_path)
    loader = StockSnapshotLoader(cloud)

    msft = get_ticker_snapshot("msft", bars_limit=5, loader=loader)
    _assert_envelope(msft)
    assert msft["found"] is True
    assert msft["symbol"] == "MSFT"
    assert msft["name_ko"] == "마이크로소프트"
    assert msft["indicators"]["drawdown_52w_pct"] == -16.8
    assert msft["evaluation"]["decision"] == "CAPPED"
    assert msft["range_52w"]["high_52w"] == 418.0
    assert len(msft["recent_bars"]) == 2
    assert msft["research"]["analystBuyPct"] == 87.0
    assert len(msft["filings"]) == 1

    brk = get_ticker_snapshot("BRK-B", loader=loader)
    assert brk["found"] is True
    assert brk["symbol"] == "BRK.B"
    assert brk["research"]["beta"] == 0.85

    missing = get_ticker_snapshot("NO_SUCH_TICKER", loader=loader)
    _assert_envelope(missing)
    assert missing["found"] is False


def test_ranked_tickers_filters_and_hard_cap(tmp_path: Path) -> None:
    cloud = _seed_snapshot(tmp_path)
    loader = StockSnapshotLoader(cloud)

    dd = get_ranked_tickers(max_drawdown_pct=-15.0, max_rows=10, loader=loader)
    _assert_envelope(dd)
    assert dd["total_matched"] == 2
    assert [r["symbol"] for r in dd["rows"]] == ["ADBE", "MSFT"]

    capped = get_ranked_tickers(max_rows=999, loader=loader)
    assert capped["filters"]["max_rows"] == 50
    assert capped["truncated"] is True

    by_ko = get_ranked_tickers(decision="매수 검토", loader=loader)
    assert by_ko["total_matched"] == 1
    assert by_ko["rows"][0]["symbol"] == "ADBE"

    bad_sort = get_ranked_tickers(sort_by="invalid_col", loader=loader)
    assert bad_sort["filters"]["sort_by"] == "drawdown_52w_pct"


def test_signals_and_filings_summary(tmp_path: Path) -> None:
    cloud = _seed_snapshot(tmp_path)
    loader = StockSnapshotLoader(cloud)

    resp = get_signals_and_filings_summary(loader=loader)
    _assert_envelope(resp)
    assert resp["truncated"] is True  # brief excerpt exceeded 1200 chars
    assert [s["symbol"] for s in resp["signals"]] == ["ADBE", "MSFT"]
    assert resp["rule_comparison"]["conservative"]["buy_count"] == 1
    assert len(resp["recent_filings"]) == 2
    assert resp["recent_filings"][0]["symbol"] == "MSFT"
    assert resp["morning_brief_excerpt"].endswith("...")


def test_transport_resolution_and_auth_fail_closed() -> None:
    assert resolve_transport(None) == "stdio"
    assert resolve_transport("streamable-http") == "streamable-http"
    with pytest.raises(ValueError):
        resolve_transport("sse-invalid")

    with pytest.raises(RuntimeError):
        build_http_app(mcp_app=_dummy_mcp_app, auth_token=None, allow_unauthenticated=False)

    open_app = build_http_app(mcp_app=_dummy_mcp_app, auth_token=None, allow_unauthenticated=True)
    status, data = _run_asgi(open_app, "GET", "/mcp")
    assert status == 200 and data["status"] == "mcp_ok"


def test_http_health_and_token_auth() -> None:
    secret = "test-super-secret-token-xyz"
    app = build_http_app(mcp_app=_dummy_mcp_app, auth_token=secret, allow_unauthenticated=False)

    # /health stays unauthenticated
    h_status, h_body = _run_asgi(app, "GET", "/health")
    assert h_status == 200
    assert h_body == {
        "status": "ok",
        "version": SERVER_VERSION,
        "transport": "streamable-http",
    }

    # Missing token -> 401
    s1, b1 = _run_asgi(app, "POST", "/mcp")
    assert s1 == 401 and b1["status"] == "unauthorized"

    # Wrong token -> 401
    s2, _ = _run_asgi(
        app,
        "POST",
        "/mcp",
        headers=[(b"authorization", b"Bearer wrong-token")],
    )
    assert s2 == 401

    # Valid Bearer token -> 200
    s3, b3 = _run_asgi(
        app,
        "POST",
        "/mcp",
        headers=[(b"authorization", f"Bearer {secret}".encode("utf-8"))],
    )
    assert s3 == 200 and b3["status"] == "mcp_ok"

    # Valid query ?token= -> 200
    s4, b4 = _run_asgi(
        app,
        "POST",
        "/mcp",
        query_string=f"token={secret}".encode("utf-8"),
    )
    assert s4 == 200 and b4["status"] == "mcp_ok"

    # Secret masking
    assert secret not in mask_secret(f"error leaking {secret}", secret)
    assert "[REDACTED]" in mask_secret(f"error leaking {secret}", secret)
