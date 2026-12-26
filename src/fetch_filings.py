"""Phase 2: SEC EDGAR Filings & Earnings Monitoring Module.

Plugs into existing stock-radar/ directory without modifying Phase 1 scripts.
Uses only standard library + requests + python-dotenv.
"""
from __future__ import annotations

import argparse
import csv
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
CONFIG_PATH = BASE_DIR / "config" / "sec_targets.json"
RAW_AUDIT_PATH = BASE_DIR / "data" / "raw" / "sec_audit.jsonl"
DB_PATH = BASE_DIR / "data" / "processed" / "market.db"
CSV_PATH = BASE_DIR / "data" / "processed" / "filings_latest.csv"

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
MF_TICKERS_URL = "https://www.sec.gov/files/company_tickers_mf.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik10}.json"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_user_agent() -> str:
    load_dotenv(BASE_DIR / ".env")
    ua = os.getenv("SEC_USER_AGENT", "").strip()
    if not ua or "@" not in ua or "your-email@example.com" in ua:
        raise ValueError(
            "SEC_USER_AGENT must be set in .env using 'AppName contact@email.com' format."
        )
    return ua


class PoliteSecClient:
    """SEC Fair Access compliant client (<= 5 req/sec default, 429/5xx backoff)."""

    def __init__(self, user_agent: str, interval_sec: float = 0.2, timeout_sec: int = 20, max_retries: int = 4):
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": user_agent,
                "Accept-Encoding": "gzip, deflate",
                "Accept": "application/json",
            }
        )
        self.interval_sec = max(interval_sec, 0.12)  # Stay safely under 10 req/sec
        self.timeout_sec = timeout_sec
        self.max_retries = max_retries
        self._last_req_ts = 0.0

    def get_json(self, url: str) -> tuple[int, bytes, dict[str, Any]]:
        backoff = 1.0
        for attempt in range(1, self.max_retries + 1):
            elapsed = time.monotonic() - self._last_req_ts
            if elapsed < self.interval_sec:
                time.sleep(self.interval_sec - elapsed)
            self._last_req_ts = time.monotonic()

            try:
                resp = self.session.get(url, timeout=self.timeout_sec)
            except requests.RequestException:
                if attempt == self.max_retries:
                    raise
                time.sleep(backoff)
                backoff *= 2
                continue

            if resp.status_code == 200:
                raw = resp.content
                return resp.status_code, raw, json.loads(raw.decode("utf-8"))

            if resp.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                retry_after = resp.headers.get("Retry-After")
                sleep_sec = float(retry_after) if retry_after and retry_after.isdigit() else backoff
                time.sleep(min(sleep_sec, 30.0))
                backoff *= 2
                continue

            resp.raise_for_status()

        raise RuntimeError(f"Exhausted retries for {url}")


def build_ticker_resolver(client: PoliteSecClient) -> dict[str, str]:
    """Optional AUTO_RESOLVE map from official SEC company & MF/ETF JSON files."""
    mapping: dict[str, str] = {}

    _, _, comp = client.get_json(TICKERS_URL)
    for row in comp.values():
        ticker = str(row.get("ticker", "")).upper().strip()
        if ticker and row.get("cik_str") is not None:
            mapping[ticker] = str(int(row["cik_str"])).zfill(10)

    _, _, mf = client.get_json(MF_TICKERS_URL)
    fields = mf.get("fields", [])
    if {"cik", "symbol"}.issubset(fields):
        cik_idx = fields.index("cik")
        sym_idx = fields.index("symbol")
        for row in mf.get("data", []):
            sym = str(row[sym_idx]).upper().strip()
            if sym and sym not in mapping and row[cik_idx] is not None:
                mapping[sym] = str(int(row[cik_idx])).zfill(10)

    return mapping


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS filings (
            symbol TEXT NOT NULL,
            accession_number TEXT NOT NULL,
            cik TEXT NOT NULL,
            entity_type TEXT NOT NULL,
            umbrella_trust INTEGER NOT NULL DEFAULT 0,
            form TEXT NOT NULL,
            filing_date TEXT NOT NULL,
            report_date TEXT,
            primary_doc TEXT,
            sec_url TEXT,
            items TEXT,
            doc_description TEXT,
            observed_utc TEXT NOT NULL,
            PRIMARY KEY (symbol, accession_number)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_filings_symbol_date ON filings (symbol, filing_date DESC)"
    )
    conn.commit()


def extract_filings(
    symbol: str,
    cik10: str,
    entity_type: str,
    umbrella_trust: bool,
    payload: dict[str, Any],
    allowed_forms: set[str],
    cutoff_date: str,
    max_items: int,
    observed_utc: str,
) -> list[dict[str, Any]]:
    recent = payload.get("filings", {}).get("recent", {})
    accessions = recent.get("accessionNumber", [])
    forms = recent.get("form", [])
    filing_dates = recent.get("filingDate", [])
    report_dates = recent.get("reportDate", [])
    primary_docs = recent.get("primaryDocument", [])
    items_list = recent.get("items", [])
    descriptions = recent.get("primaryDocDescription", [])

    cik_int = str(int(cik10))
    rows: list[dict[str, Any]] = []

    for i, acc in enumerate(accessions):
        form = str(forms[i]).strip() if i < len(forms) else ""
        if form not in allowed_forms:
            continue
        fdate = str(filing_dates[i]).strip() if i < len(filing_dates) else ""
        if fdate < cutoff_date:
            continue

        rdate = str(report_dates[i]).strip() if i < len(report_dates) else ""
        pdoc = str(primary_docs[i]).strip() if i < len(primary_docs) else ""
        raw_items = items_list[i] if i < len(items_list) else []
        if isinstance(raw_items, list):
            items_str = ",".join(str(x).strip() for x in raw_items if str(x).strip())
        else:
            items_str = str(raw_items).strip()
        desc = str(descriptions[i]).strip() if i < len(descriptions) else ""

        acc_nodash = acc.replace("-", "")
        sec_url = (
            f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/{pdoc}"
            if pdoc
            else f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{acc_nodash}/{acc}-index.htm"
        )

        rows.append(
            {
                "symbol": symbol,
                "accession_number": acc,
                "cik": cik10,
                "entity_type": entity_type,
                "umbrella_trust": 1 if umbrella_trust else 0,
                "form": form,
                "filing_date": fdate,
                "report_date": rdate,
                "primary_doc": pdoc,
                "sec_url": sec_url,
                "items": items_str,
                "doc_description": desc,
                "observed_utc": observed_utc,
            }
        )
        if len(rows) >= max_items:
            break

    return rows


def append_audit(record: dict[str, Any], path: Path | None = None) -> None:
    target = path or RAW_AUDIT_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def upsert_filings(conn: sqlite3.Connection, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    conn.executemany(
        """
        INSERT INTO filings (
            symbol, accession_number, cik, entity_type, umbrella_trust,
            form, filing_date, report_date, primary_doc, sec_url,
            items, doc_description, observed_utc
        ) VALUES (
            :symbol, :accession_number, :cik, :entity_type, :umbrella_trust,
            :form, :filing_date, :report_date, :primary_doc, :sec_url,
            :items, :doc_description, :observed_utc
        )
        ON CONFLICT(symbol, accession_number) DO UPDATE SET
            form = excluded.form,
            filing_date = excluded.filing_date,
            report_date = excluded.report_date,
            primary_doc = excluded.primary_doc,
            sec_url = excluded.sec_url,
            items = excluded.items,
            doc_description = excluded.doc_description,
            observed_utc = excluded.observed_utc
        """,
        rows,
    )
    conn.commit()


def export_latest_csv(conn: sqlite3.Connection, symbols: list[str], path: Path | None = None) -> int:
    target = path or CSV_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    cols = [
        "symbol",
        "entity_type",
        "form",
        "filing_date",
        "report_date",
        "primary_doc",
        "sec_url",
        "items",
    ]
    placeholders = ",".join("?" for _ in symbols)
    query = f"""
        SELECT {", ".join(cols)}
        FROM filings
        WHERE symbol IN ({placeholders})
        ORDER BY symbol ASC, filing_date DESC, accession_number DESC
    """
    rows = conn.execute(query, symbols).fetchall()
    with target.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(cols)
        writer.writerows(rows)
    return len(rows)


def run(mode: str, config_path: Path = CONFIG_PATH) -> None:
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    defaults = cfg["defaults"]
    profiles = {k: set(v) for k, v in cfg["form_profiles"].items()}
    targets = cfg["targets"]

    if mode == "smoke":
        targets = [t for t in targets if t["symbol"] in {"NVDA", "CPNG"}]

    user_agent = load_user_agent()
    client = PoliteSecClient(
        user_agent=user_agent,
        interval_sec=float(defaults.get("request_interval_sec", 0.2)),
        timeout_sec=int(defaults.get("timeout_sec", 20)),
        max_retries=int(defaults.get("max_retries", 4)),
    )

    cutoff_date = (
        datetime.now(timezone.utc) - timedelta(days=int(defaults.get("lookback_days", 120)))
    ).strftime("%Y-%m-%d")
    max_per_symbol = int(defaults.get("max_filings_per_symbol", 15))

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    init_db(conn)

    resolver: dict[str, str] | None = None
    cik_cache: dict[str, tuple[int, bytes, dict[str, Any]]] = {}

    try:
        for t in targets:
            symbol = t["symbol"].upper()
            entity_type = t["entity_type"]
            cik = (t.get("cik") or "").strip()
            umbrella_trust = bool(t.get("umbrella_trust", False))
            allowed_forms = profiles[entity_type]

            if not cik or cik.upper() == "AUTO_RESOLVE":
                if resolver is None:
                    resolver = build_ticker_resolver(client)
                cik = resolver.get(symbol, "")
                if not cik:
                    append_audit(
                        {
                            "observed_utc": utc_now_iso(),
                            "symbol": symbol,
                            "cik": "UNRESOLVED",
                            "http_status": None,
                            "raw_sha256": None,
                            "matched_count": 0,
                        }
                    )
                    print(f"[WARN] {symbol}: CIK unresolved")
                    continue

            cik10 = str(int(cik)).zfill(10)
            if cik10 not in cik_cache:
                url = SUBMISSIONS_URL.format(cik10=cik10)
                cik_cache[cik10] = client.get_json(url)
            http_status, raw_bytes, payload = cik_cache[cik10]
            raw_sha256 = hashlib.sha256(raw_bytes).hexdigest()
            observed_utc = utc_now_iso()

            matched = extract_filings(
                symbol=symbol,
                cik10=cik10,
                entity_type=entity_type,
                umbrella_trust=umbrella_trust,
                payload=payload,
                allowed_forms=allowed_forms,
                cutoff_date=cutoff_date,
                max_items=max_per_symbol,
                observed_utc=observed_utc,
            )
            upsert_filings(conn, matched)
            append_audit(
                {
                    "observed_utc": observed_utc,
                    "symbol": symbol,
                    "cik": cik10,
                    "http_status": http_status,
                    "raw_sha256": raw_sha256,
                    "matched_count": len(matched),
                }
            )
            tag = " (umbrella trust)" if umbrella_trust else ""
            print(f"[OK] {symbol} CIK={cik10} matched={len(matched)}{tag}")

        active_symbols = [t["symbol"].upper() for t in targets]
        csv_rows = export_latest_csv(conn, active_symbols)
        print(f"[DONE] Exported {csv_rows} rows -> {CSV_PATH}")
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch SEC EDGAR filing metadata.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--smoke", action="store_true", help="Test NVDA + CPNG only.")
    group.add_argument("--all", action="store_true", help="Fetch all configured tickers.")
    args = parser.parse_args()
    run("smoke" if args.smoke else "all")
    return 0


if __name__ == "__main__":
    sys.exit(main())
