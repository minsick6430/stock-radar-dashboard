from __future__ import annotations

import math
import sqlite3
import sys
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "processed" / "market.db"
OUT_CSV = BASE_DIR / "data" / "processed" / "indicators_latest.csv"

TRADING_DAYS_YEAR = 252


def safe_round(val: float | None, digits: int = 4) -> float | None:
    if val is None or pd.isna(val) or math.isinf(float(val)):
        return None
    return round(float(val), digits)


def compute_for_symbol(sym: str, df: pd.DataFrame) -> dict[str, object]:
    g = df.sort_values("bar_ts_utc").reset_index(drop=True).copy()
    g["ret"] = g["close"].pct_change()
    n = len(g)
    last = g.iloc[-1]

    sma_20 = g["close"].rolling(window=20, min_periods=20).mean().iloc[-1]
    sma_50 = g["close"].rolling(window=50, min_periods=50).mean().iloc[-1]

    vol_20d = g["ret"].rolling(window=20, min_periods=20).std(ddof=1).iloc[-1]
    vol_20d_ann = vol_20d * math.sqrt(TRADING_DAYS_YEAR) * 100.0 if pd.notna(vol_20d) else None

    vol_avg_20 = g["volume"].rolling(window=20, min_periods=20).mean().iloc[-1]
    vol_ratio_20 = (last["volume"] / vol_avg_20) if (pd.notna(vol_avg_20) and vol_avg_20 > 0) else None

    high_20d = g["high"].rolling(window=20, min_periods=20).max().iloc[-1]
    dd_20d = ((last["close"] / high_20d) - 1.0) * 100.0 if (pd.notna(high_20d) and high_20d > 0) else None

    high_52w = g["high"].rolling(window=TRADING_DAYS_YEAR, min_periods=TRADING_DAYS_YEAR).max().iloc[-1]
    dd_52w = ((last["close"] / high_52w) - 1.0) * 100.0 if (pd.notna(high_52w) and high_52w > 0) else None

    daily_ret_pct = (last["ret"] * 100.0) if pd.notna(last["ret"]) else None
    history_status = "ok" if n >= TRADING_DAYS_YEAR else "short_history"

    return {
        "symbol": sym,
        "as_of_date": str(last["bar_ts_utc"])[:10],
        "bars_count": int(n),
        "close": safe_round(last["close"], 4),
        "daily_return_pct": safe_round(daily_ret_pct, 2),
        "sma_20": safe_round(sma_20, 4),
        "sma_50": safe_round(sma_50, 4),
        "vol_20d_ann_pct": safe_round(vol_20d_ann, 2),
        "vol_ratio_20d": safe_round(vol_ratio_20, 2),
        "drawdown_20d_pct": safe_round(dd_20d, 2),
        "drawdown_52w_pct": safe_round(dd_52w, 2),
        "history_status": history_status,
    }


def main() -> int:
    if not DB_PATH.exists():
        print(f"[오류] DB 파일을 찾을 수 없습니다: {DB_PATH}", file=sys.stderr)
        return 1

    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query(
        """
        SELECT symbol, bar_ts_utc, open, high, low, close, volume
        FROM bars
        ORDER BY symbol ASC, bar_ts_utc ASC
        """,
        conn,
    )
    conn.close()

    if df.empty:
        print("[오류] bars 테이블에 데이터가 없습니다. fetch_bars.py를 먼저 실행하세요.", file=sys.stderr)
        return 1

    rows = [compute_for_symbol(sym, group) for sym, group in df.groupby("symbol", sort=True)]
    out_df = pd.DataFrame(rows)

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")
    print(f"[OK] 지표 계산 완료: {len(out_df)}종목 -> {OUT_CSV.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
