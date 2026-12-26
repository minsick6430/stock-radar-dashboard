"""stock-radar 클라우드 배포용 읽기 전용 스냅샷 내보내기 (v3.2).

역할:
- 로컬 market.db (data/processed/market.db 또는 data/market.db)에서 일별 OHLCV를 읽어
  경량 CSV(data/cloud/bars_daily_snapshot.csv)로 내보냅니다.
- data/processed/의 안전한 요약 산출물을 원본 수정 없이 data/cloud/로 복사합니다.
- 공개 환율 API(무료·키 불필요)로 최신 USD/KRW 환율을 조회해 snapshot_meta.json에 기록합니다.
  (오프라인/오류 시에도 실패하지 않고 null로 안전 저장)
- .env, API 키, 계좌 잔고, 원본 DB, raw 파일은 절대 복사하지 않습니다.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import os
import shutil
import sqlite3
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.request import Request, urlopen

import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
PROCESSED_DIR = ROOT_DIR / "data" / "processed"
CLOUD_DIR = ROOT_DIR / "data" / "cloud"

DB_CANDIDATES = (
    PROCESSED_DIR / "market.db",
    ROOT_DIR / "data" / "market.db",
)

BARS_SNAPSHOT_NAME = "bars_daily_snapshot.csv"
SNAPSHOT_META_NAME = "snapshot_meta.json"
BARS_COLUMNS = ["symbol", "date", "open", "high", "low", "close", "volume"]
KST = timezone(timedelta(hours=9))

SUMMARY_FILES = (
    "indicators_latest.csv",
    "paper_plan_swing_latest.json",
    "rule_comparison_latest.json",
    "morning_brief_latest.md",
    "last_run_status.json",
    "filings_latest.csv",
)

FORBIDDEN_NAMES = {".env", ".env.local", ".env.phase2", "secrets.toml"}


def _connect_ro(db_path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)


def fetch_usd_krw_rate(timeout_sec: float = 5.0) -> tuple[float | None, str | None, str | None]:
    """공개 환율 API에서 USD/KRW 환율을 조회합니다 (API 키 불필요, 실패 시 None)."""
    sources = (
        ("frankfurter", "https://api.frankfurter.app/latest?from=USD&to=KRW"),
        ("open.er-api", "https://open.er-api.com/v6/latest/USD"),
    )
    for src_name, url in sources:
        try:
            req = Request(url, headers={"User-Agent": "stock-radar-snapshot/3.2"})
            with urlopen(req, timeout=timeout_sec) as resp:
                if getattr(resp, "status", 200) != 200:
                    continue
                payload = json.loads(resp.read().decode("utf-8"))
            rates = payload.get("rates") if isinstance(payload, dict) else None
            val = rates.get("KRW") if isinstance(rates, dict) else None
            if val is not None:
                fx_rate = round(float(val), 2)
                if 500.0 < fx_rate < 5000.0:
                    fx_date = payload.get("date") or payload.get("time_last_update_utc")
                    fx_date_str = str(fx_date)[:10] if fx_date else datetime.now(KST).strftime("%Y-%m-%d")
                    return fx_rate, fx_date_str, src_name
        except (URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError):
            continue
    return None, None, None


def find_market_db(root_dir: Path | None = None) -> Path | None:
    candidates = (
        (root_dir / "data" / "processed" / "market.db", root_dir / "data" / "market.db")
        if root_dir is not None
        else DB_CANDIDATES
    )
    for path in candidates:
        if path.is_file():
            return path
    return None


def export_bars_snapshot(db_path: Path, out_csv: Path) -> int:
    conn: sqlite3.Connection | None = None
    try:
        conn = _connect_ro(db_path)
        cur = conn.cursor()
        tables = {row[0] for row in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "bars" not in tables:
            print("[건너뜀] market.db에 'bars' 테이블이 없습니다.")
            return 0
        cols = {row[1] for row in cur.execute("PRAGMA table_info(bars)").fetchall()}
        date_col = next((c for c in ("bar_ts_utc", "date", "timestamp") if c in cols), None)
        if not date_col or not {"symbol", "close"}.issubset(cols):
            print("[건너뜀] 'bars' 테이블에 필수 컬럼(symbol, date/bar_ts_utc, close)이 없습니다.")
            return 0
        select_cols = ["symbol", date_col] + [c for c in ("open", "high", "low", "close", "volume") if c in cols]
        where_clause = "WHERE timeframe = '1Day'" if "timeframe" in cols else ""
        df = pd.read_sql_query(
            f"SELECT {', '.join(select_cols)} FROM bars {where_clause} ORDER BY symbol ASC, {date_col} ASC",
            conn,
        )
        if df.empty and where_clause:
            df = pd.read_sql_query(
                f"SELECT {', '.join(select_cols)} FROM bars ORDER BY symbol ASC, {date_col} ASC",
                conn,
            )
        if df.empty:
            print("[건너뜀] 'bars' 테이블이 비어 있습니다.")
            return 0
        df["symbol"] = df["symbol"].astype(str).str.strip().str.upper()
        df["date"] = df[date_col].astype(str).str[:10]
        for col in ("open", "high", "low", "close", "volume"):
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")
            elif col in ("open", "high", "low"):
                df[col] = df["close"]
            else:
                df[col] = 0.0
        out_df = (
            df.dropna(subset=["date", "close"])
            .drop_duplicates(subset=["symbol", "date"], keep="last")
            .sort_values(["symbol", "date"])
            .reset_index(drop=True)[BARS_COLUMNS]
        )
        out_csv.parent.mkdir(parents=True, exist_ok=True)
        out_df.to_csv(out_csv, index=False, encoding="utf-8-sig")
        return len(out_df)
    finally:
        if conn is not None:
            conn.close()


def export_filings_from_db(db_path: Path, out_csv: Path) -> int:
    conn: sqlite3.Connection | None = None
    try:
        conn = _connect_ro(db_path)
        cur = conn.cursor()
        tables = {row[0] for row in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "filings" not in tables:
            return 0
        cols = [row[1] for row in cur.execute("PRAGMA table_info(filings)").fetchall()]
        wanted = [c for c in ("symbol", "entity_type", "form", "filing_date", "report_date", "primary_doc", "sec_url", "items") if c in cols]
        if not wanted:
            return 0
        order_cols = [c for c in ("symbol", "filing_date") if c in wanted]
        order_sql = f"ORDER BY {', '.join(order_cols)}" if order_cols else ""
        df = pd.read_sql_query(f"SELECT {', '.join(wanted)} FROM filings {order_sql}", conn)
        if df.empty:
            return 0
        out_csv.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out_csv, index=False, encoding="utf-8-sig")
        return len(df)
    except sqlite3.Error:
        return 0
    finally:
        if conn is not None:
            conn.close()


def export_all_snapshots(root_dir: Path | None = None, fetch_fx: bool = True) -> dict[str, int]:
    base = root_dir or ROOT_DIR
    processed_dir = base / "data" / "processed"
    cloud_dir = base / "data" / "cloud"
    cloud_dir.mkdir(parents=True, exist_ok=True)

    exported: dict[str, int] = {}
    db_path = find_market_db(base)

    print("=== stock-radar 클라우드 스냅샷 내보내기 시작 ===")
    if db_path is not None:
        bars_out = cloud_dir / BARS_SNAPSHOT_NAME
        bar_rows = export_bars_snapshot(db_path, bars_out)
        if bar_rows > 0:
            print(f"[OK] {BARS_SNAPSHOT_NAME}: {bar_rows:,}행 ({bars_out.stat().st_size / 1024.0:.1f} KB) <- {db_path.name}")
            exported[BARS_SNAPSHOT_NAME] = bar_rows
    else:
        print("[안내] 로컬 market.db를 찾지 못해 일봉 스냅샷 생성을 건너뜁니다.")

    for filename in SUMMARY_FILES:
        if filename.lower() in FORBIDDEN_NAMES:
            continue
        src = processed_dir / filename
        dst = cloud_dir / filename
        if src.is_file():
            shutil.copy2(src, dst)
            size_kb = dst.stat().st_size / 1024.0
            row_count = -1
            if filename.endswith(".csv"):
                try:
                    row_count = len(pd.read_csv(dst, encoding="utf-8-sig"))
                except Exception:
                    row_count = -1
            if row_count >= 0:
                print(f"[OK] {filename}: {row_count:,}행 ({size_kb:.1f} KB)")
            else:
                print(f"[OK] {filename}: 복사 완료 ({size_kb:.1f} KB)")
            exported[filename] = max(row_count, 1)
        elif filename == "filings_latest.csv" and db_path is not None:
            cnt = export_filings_from_db(db_path, dst)
            if cnt > 0:
                print(f"[OK] {filename}: {cnt:,}행 ({dst.stat().st_size / 1024.0:.1f} KB) <- market.db filings 테이블")
                exported[filename] = cnt
            else:
                print(f"[건너뜀] {filename}: 원본 파일 없음")
        else:
            print(f"[건너뜀] {filename}: 원본 파일 없음")

    # snapshot_meta.json 생성 (시크릿 없는 공개 메타데이터 + USD/KRW 환율)
    bars_csv_path = cloud_dir / BARS_SNAPSHOT_NAME
    as_of_date = None
    ticker_count = 0
    bar_rows = 0
    if bars_csv_path.is_file():
        try:
            bars_meta_df = pd.read_csv(bars_csv_path, usecols=["symbol", "date"], encoding="utf-8-sig")
            if not bars_meta_df.empty:
                bar_rows = int(len(bars_meta_df))
                ticker_count = int(bars_meta_df["symbol"].astype(str).str.strip().str.upper().nunique())
                valid_dates = bars_meta_df["date"].astype(str).str[:10].dropna()
                if not valid_dates.empty:
                    as_of_date = str(valid_dates.max())
        except Exception:
            pass

    filings_rows = 0
    filings_csv_path = cloud_dir / "filings_latest.csv"
    if filings_csv_path.is_file():
        try:
            filings_rows = int(len(pd.read_csv(filings_csv_path, encoding="utf-8-sig")))
        except Exception:
            filings_rows = 0

    usd_krw, fx_date, fx_source = fetch_usd_krw_rate() if fetch_fx else (None, None, None)

    meta_payload: dict[str, Any] = {
        "as_of_date": as_of_date,
        "generated_at_kst": datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"),
        "ticker_count": ticker_count,
        "bar_rows": bar_rows,
        "filings_rows": filings_rows,
        "source": "github-actions" if os.getenv("GITHUB_ACTIONS") == "true" else "local-windows",
        "usd_krw": usd_krw,
        "fx_date": fx_date,
        "fx_source": fx_source,
    }
    meta_path = cloud_dir / SNAPSHOT_META_NAME
    meta_path.write_text(json.dumps(meta_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    exported[SNAPSHOT_META_NAME] = 1
    fx_log = f"{usd_krw:,.2f}원 ({fx_source})" if usd_krw else "미조회(null)"
    print(f"[OK] {SNAPSHOT_META_NAME}: as_of={as_of_date or 'N/A'} | tickers={ticker_count} | bars={bar_rows:,} | usd_krw={fx_log}")

    leaked = [
        p.name
        for p in cloud_dir.iterdir()
        if p.name.startswith(".env") or p.suffix.lower() in {".db", ".sqlite", ".key", ".pem", ".log"}
    ]
    if leaked:
        raise RuntimeError(f"보안 경고: 허용되지 않은 파일이 data/cloud/에 감지되었습니다: {leaked}")

    print("------------------------------------------------")
    print(f"총 {len(exported)}개 스냅샷 파일 준비 완료 -> {cloud_dir}")
    print("[보안 확인] .env / API 키 / 계좌 잔고 / 원본 DB 파일 복사 0건")
    return exported


def main() -> int:
    export_all_snapshots()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
