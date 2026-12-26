from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config" / "tickers.json"
RAW_DIR = BASE_DIR / "data" / "raw"
DB_PATH = BASE_DIR / "data" / "processed" / "market.db"

DEFAULT_BASE_URL = "https://data.alpaca.markets"
DEFAULT_FEED = "iex"
DEFAULT_TIMEFRAME = "1Day"
DEFAULT_ADJUSTMENT = "split"
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def mask_secrets(text: str, secrets: tuple[str, ...]) -> str:
    masked = text
    for secret in secrets:
        if secret and len(secret) >= 4:
            masked = masked.replace(secret, "***REDACTED***")
    return masked


def load_credentials() -> tuple[str, str, str]:
    load_dotenv(BASE_DIR / ".env")
    api_key = os.getenv("APCA_API_KEY_ID", "").strip()
    api_secret = os.getenv("APCA_API_SECRET_KEY", "").strip()
    base_url = os.getenv("APCA_DATA_BASE_URL", DEFAULT_BASE_URL).strip().rstrip("/")
    if not api_key or not api_secret:
        raise RuntimeError(
            ".env 파일에 APCA_API_KEY_ID 및 APCA_API_SECRET_KEY를 먼저 설정하세요."
        )
    return api_key, api_secret, base_url


def load_symbols() -> list[str]:
    with CONFIG_PATH.open("r", encoding="utf-8") as f:
        payload = json.load(f)
    return [item["symbol"].strip().upper() for item in payload["tickers"]]


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS bars (
            symbol TEXT NOT NULL,
            timeframe TEXT NOT NULL,
            bar_ts_utc TEXT NOT NULL,
            feed TEXT NOT NULL,
            open REAL NOT NULL,
            high REAL NOT NULL,
            low REAL NOT NULL,
            close REAL NOT NULL,
            volume INTEGER NOT NULL,
            trade_count INTEGER,
            vwap REAL,
            adjustment TEXT NOT NULL,
            ingested_utc TEXT NOT NULL,
            PRIMARY KEY (symbol, timeframe, bar_ts_utc, feed)
        )
        """
    )
    conn.commit()


def request_with_backoff(
    session: requests.Session,
    url: str,
    params: dict[str, Any],
    headers: dict[str, str],
    secrets: tuple[str, ...],
    max_retries: int = 5,
    base_delay: float = 1.0,
) -> requests.Response:
    for attempt in range(max_retries):
        try:
            resp = session.get(url, params=params, headers=headers, timeout=20)
        except requests.RequestException as exc:
            if attempt == max_retries - 1:
                raise RuntimeError(f"네트워크 요청 실패: {mask_secrets(str(exc), secrets)}") from None
            time.sleep(base_delay * (2**attempt))
            continue

        if resp.status_code in RETRYABLE_STATUS:
            if attempt == max_retries - 1:
                return resp
            retry_after = resp.headers.get("Retry-After")
            delay = float(retry_after) if retry_after and retry_after.isdigit() else base_delay * (2**attempt)
            time.sleep(min(delay, 30.0))
            continue

        return resp

    raise RuntimeError("최대 재시도 횟수를 초과했습니다.")


def fetch_symbol_bars(
    session: requests.Session,
    symbol: str,
    start: str,
    end: str,
    feed: str,
    timeframe: str,
    adjustment: str,
    base_url: str,
    headers: dict[str, str],
    secrets: tuple[str, ...],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    url = f"{base_url}/v2/stocks/bars"
    page_token: str | None = None
    page_count = 0
    last_status = 0
    bars_out: list[dict[str, Any]] = []
    hasher = hashlib.sha256()

    while True:
        params: dict[str, Any] = {
            "symbols": symbol,
            "timeframe": timeframe,
            "start": start,
            "end": end,
            "feed": feed,
            "adjustment": adjustment,
            "limit": 10000,
            "sort": "asc",
        }
        if page_token:
            params["page_token"] = page_token

        resp = request_with_backoff(session, url, params, headers, secrets)
        last_status = resp.status_code
        page_count += 1
        hasher.update(resp.content)

        if resp.status_code != 200:
            safe_body = mask_secrets(resp.text[:200], secrets)
            raise RuntimeError(f"[{symbol}] HTTP {resp.status_code}: {safe_body}")

        payload = resp.json()
        page_bars = payload.get("bars", {}).get(symbol, []) or []
        bars_out.extend(page_bars)

        page_token = payload.get("next_page_token")
        if not page_token:
            break

    audit = {
        "observed_utc": utc_now_iso(),
        "symbol": symbol,
        "http_status": last_status,
        "row_count": len(bars_out),
        "raw_sha256": hasher.hexdigest(),
        "page_count": page_count,
    }
    return bars_out, audit


def append_audit_jsonl(audit: dict[str, Any]) -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    day_stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    audit_path = RAW_DIR / f"fetch_audit_{day_stamp}.jsonl"
    with audit_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(audit, ensure_ascii=False) + "\n")


def upsert_bars(
    conn: sqlite3.Connection,
    symbol: str,
    timeframe: str,
    feed: str,
    adjustment: str,
    bars: list[dict[str, Any]],
) -> int:
    ingested = utc_now_iso()
    rows = [
        (
            symbol,
            timeframe,
            bar["t"],
            feed,
            float(bar["o"]),
            float(bar["h"]),
            float(bar["l"]),
            float(bar["c"]),
            int(bar["v"]),
            int(bar["n"]) if bar.get("n") is not None else None,
            float(bar["vw"]) if bar.get("vw") is not None else None,
            adjustment,
            ingested,
        )
        for bar in bars
    ]
    conn.executemany(
        """
        INSERT INTO bars (
            symbol, timeframe, bar_ts_utc, feed,
            open, high, low, close, volume,
            trade_count, vwap, adjustment, ingested_utc
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(symbol, timeframe, bar_ts_utc, feed) DO UPDATE SET
            open = excluded.open,
            high = excluded.high,
            low = excluded.low,
            close = excluded.close,
            volume = excluded.volume,
            trade_count = excluded.trade_count,
            vwap = excluded.vwap,
            adjustment = excluded.adjustment,
            ingested_utc = excluded.ingested_utc
        """,
        rows,
    )
    conn.commit()
    return len(rows)


def parse_args() -> argparse.Namespace:
    default_end = datetime.now(timezone.utc).date().isoformat()
    default_start = (datetime.now(timezone.utc).date() - timedelta(days=400)).isoformat()

    parser = argparse.ArgumentParser(description="Alpaca Market Data v2 일봉 수집기 (읽기 전용)")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--symbol", type=str, help="단일 종목 스모크 테스트 (예: VOO)")
    group.add_argument("--all", action="store_true", help="config/tickers.json 전체 수집")
    parser.add_argument("--start", type=str, default=default_start, help="시작일 YYYY-MM-DD")
    parser.add_argument("--end", type=str, default=default_end, help="종료일 YYYY-MM-DD")
    parser.add_argument("--feed", type=str, default=DEFAULT_FEED, help="데이터 피드 (기본: iex)")
    parser.add_argument("--timeframe", type=str, default=DEFAULT_TIMEFRAME, help="봉 주기 (기본: 1Day)")
    parser.add_argument("--adjustment", type=str, default=DEFAULT_ADJUSTMENT, help="수정주가 옵션 (기본: split)")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    symbols = load_symbols() if args.all else [args.symbol.strip().upper()]

    try:
        api_key, api_secret, base_url = load_credentials()
    except RuntimeError as exc:
        print(f"[오류] {exc}", file=sys.stderr)
        return 1

    secrets = (api_key, api_secret)
    headers = {
        "Accept": "application/json",
        "APCA-API-KEY-ID": api_key,
        "APCA-API-SECRET-KEY": api_secret,
    }

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    init_db(conn)

    failed = 0
    with requests.Session() as session:
        for sym in symbols:
            try:
                bars, audit = fetch_symbol_bars(
                    session=session,
                    symbol=sym,
                    start=args.start,
                    end=args.end,
                    feed=args.feed,
                    timeframe=args.timeframe,
                    adjustment=args.adjustment,
                    base_url=base_url,
                    headers=headers,
                    secrets=secrets,
                )
                append_audit_jsonl(audit)
                upserted = upsert_bars(conn, sym, args.timeframe, args.feed, args.adjustment, bars)
                total = conn.execute(
                    "SELECT COUNT(*) FROM bars WHERE symbol = ? AND timeframe = ? AND feed = ?",
                    (sym, args.timeframe, args.feed),
                ).fetchone()[0]
                print(
                    f"[OK] {sym:5s} | pages={audit['page_count']} | fetched={upserted:4d} | db_total={total:4d}"
                )
            except Exception as exc:
                failed += 1
                print(f"[FAIL] {sym:5s} | {mask_secrets(str(exc), secrets)}", file=sys.stderr)

    conn.close()
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
