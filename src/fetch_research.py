"""Free daily research snapshot collector for Minsik 100 Swing universe (yfinance, read-only).

Fetches analyst consensus, targets, recent upgrades/downgrades, 4Q earnings surprises,
valuation multiples, dividend yield & ex-dividend date, EPS, profitability/growth/cash
metrics, short interest, beta, next earnings date, and top 5 news items for ONLY the
100 Swing tickers in config/tickers_swing.json (zero Core tickers).
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
SWING_CFG = ROOT_DIR / "config" / "tickers_swing.json"
OUT_PATH = ROOT_DIR / "data" / "cloud" / "research_snapshot.json"
SLEEP_SEC = 0.3


def _to_yf_symbol(symbol: str) -> str:
    """Convert Alpaca-style dot class tickers (BRK.B) to Yahoo Finance hyphen format (BRK-B)."""
    return symbol.strip().upper().replace(".", "-")


def _safe_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        num = float(val)
        if num != num or num in (float("inf"), float("-inf")):
            return None
        return round(num, 6)
    except (TypeError, ValueError):
        return None


def _safe_int(val: Any) -> int | None:
    num = _safe_float(val)
    return int(round(num)) if num is not None else None


def _ts_to_iso_date(val: Any) -> str | None:
    if val is None:
        return None
    try:
        if isinstance(val, (int, float)):
            if val <= 0:
                return None
            return datetime.fromtimestamp(float(val), tz=timezone.utc).strftime("%Y-%m-%d")
        if hasattr(val, "strftime"):
            return val.strftime("%Y-%m-%d")
        txt = str(val).strip()
        return txt[:10] if len(txt) >= 10 and txt[4] == "-" else None
    except Exception:
        return None


def load_swing_symbols(cfg_path: Path = SWING_CFG) -> list[str]:
    if not cfg_path.exists():
        return []
    raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    items = raw.get("tickers", raw) if isinstance(raw, dict) else raw
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        sym = str((item.get("symbol") if isinstance(item, dict) else item) or "").strip().upper()
        if sym and sym not in seen:
            seen.add(sym)
            out.append(sym)
    return out


def _extract_analyst_counts(ticker: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "analystBuy": None,
        "analystHold": None,
        "analystSell": None,
        "analystTotal": None,
        "analystBuyPct": None,
        "analystHoldPct": None,
        "analystSellPct": None,
    }
    try:
        rec = getattr(ticker, "recommendations_summary", None)
        if rec is None or getattr(rec, "empty", True):
            return out
        row = rec.iloc[0]
        buy = (_safe_int(row.get("strongBuy")) or 0) + (_safe_int(row.get("buy")) or 0)
        hold = _safe_int(row.get("hold")) or 0
        sell = (_safe_int(row.get("sell")) or 0) + (_safe_int(row.get("strongSell")) or 0)
        total = buy + hold + sell
        if total > 0:
            out.update({
                "analystBuy": buy,
                "analystHold": hold,
                "analystSell": sell,
                "analystTotal": total,
                "analystBuyPct": round(buy * 100.0 / total, 1),
                "analystHoldPct": round(hold * 100.0 / total, 1),
                "analystSellPct": round(sell * 100.0 / total, 1),
            })
    except Exception:
        pass
    return out


def _extract_recent_upgrades(ticker: Any) -> dict[str, int]:
    res = {"upgrades30d": 0, "downgrades30d": 0, "upgrades90d": 0, "downgrades90d": 0}
    try:
        df = getattr(ticker, "upgrades_downgrades", None)
        if df is None or getattr(df, "empty", True):
            return res
        now = datetime.now(tz=timezone.utc)
        for idx, row in df.iterrows():
            try:
                dt = idx.to_pydatetime() if hasattr(idx, "to_pydatetime") else datetime.fromisoformat(str(idx)[:19])
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                days = (now - dt).days
            except Exception:
                continue
            if days < 0 or days > 90:
                continue
            act = str(row.get("Action") or "").strip().lower()
            if act in {"up", "upgrade"}:
                res["upgrades90d"] += 1
                if days <= 30:
                    res["upgrades30d"] += 1
            elif act in {"down", "downgrade"}:
                res["downgrades90d"] += 1
                if days <= 30:
                    res["downgrades30d"] += 1
    except Exception:
        pass
    return res


def _extract_earnings_surprises(ticker: Any) -> list[dict[str, Any]]:
    surprises: list[dict[str, Any]] = []
    try:
        ed = getattr(ticker, "earnings_dates", None)
        if ed is None or getattr(ed, "empty", True):
            return surprises
        for idx, row in ed.iterrows():
            pct = _safe_float(row.get("Surprise(%)"))
            if pct is None:
                continue
            surprises.append({
                "date": _ts_to_iso_date(idx),
                "epsEstimate": _safe_float(row.get("EPS Estimate")),
                "reportedEps": _safe_float(row.get("Reported EPS")),
                "surprisePct": round(pct, 2),
            })
            if len(surprises) >= 4:
                break
    except Exception:
        pass
    return surprises


def _extract_next_earnings_date(ticker: Any, info: dict[str, Any]) -> str | None:
    try:
        cal = getattr(ticker, "calendar", None)
        if isinstance(cal, dict):
            ed = cal.get("Earnings Date")
            if isinstance(ed, (list, tuple)) and ed:
                iso = _ts_to_iso_date(ed[0])
                if iso:
                    return iso
            iso = _ts_to_iso_date(ed)
            if iso:
                return iso
    except Exception:
        pass
    return _ts_to_iso_date(info.get("earningsTimestamp") or info.get("earningsTimestampStart"))


def _extract_news(ticker: Any, limit: int = 5) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    try:
        raw_news = getattr(ticker, "news", None) or []
        for entry in raw_news:
            if not isinstance(entry, dict):
                continue
            content = entry.get("content") if isinstance(entry.get("content"), dict) else entry
            title = str(content.get("title") or entry.get("title") or "").strip()
            link_obj = content.get("canonicalUrl") or content.get("clickThroughUrl") or {}
            link = (
                str(link_obj.get("url") or "").strip()
                if isinstance(link_obj, dict)
                else str(entry.get("link") or content.get("link") or "").strip()
            )
            pub_obj = content.get("provider") or {}
            publisher = (
                str(pub_obj.get("displayName") or "").strip()
                if isinstance(pub_obj, dict)
                else str(entry.get("publisher") or "").strip()
            )
            pub_ts = content.get("pubDate") or entry.get("providerPublishTime")
            published = _ts_to_iso_date(pub_ts) or ""
            if title and link.startswith(("http://", "https://")):
                items.append({
                    "title": title[:220],
                    "publisher": publisher[:60],
                    "link": link,
                    "published": published,
                })
            if len(items) >= limit:
                break
    except Exception:
        pass
    return items


def fetch_symbol_research(yf_module: Any, symbol: str) -> dict[str, Any]:
    ticker = yf_module.Ticker(_to_yf_symbol(symbol))
    info = ticker.info or {}
    if not isinstance(info, dict):
        info = {}

    analyst = _extract_analyst_counts(ticker)
    upgrades = _extract_recent_upgrades(ticker)
    surprises = _extract_earnings_surprises(ticker)
    news = _extract_news(ticker, limit=5)

    div_yield_raw = _safe_float(info.get("dividendYield"))
    # yfinance sometimes returns dividendYield as percentage (e.g. 2.45) or decimal (0.0245)
    # normalize to decimal if > 0.25 (e.g., 2.45 -> 0.0245)
    if div_yield_raw is not None and div_yield_raw > 0.25:
        div_yield_raw = round(div_yield_raw / 100.0, 6)

    return {
        **analyst,
        "analystCount": _safe_int(info.get("numberOfAnalystOpinions")) or analyst.get("analystTotal"),
        "targetLow": _safe_float(info.get("targetLowPrice")),
        "targetMean": _safe_float(info.get("targetMeanPrice")),
        "targetHigh": _safe_float(info.get("targetHighPrice")),
        **upgrades,
        "earningsSurprises": surprises,
        "trailingPE": _safe_float(info.get("trailingPE")),
        "forwardPE": _safe_float(info.get("forwardPE")),
        "pegRatio": _safe_float(info.get("pegRatio") or info.get("trailingPegRatio")),
        "priceToBook": _safe_float(info.get("priceToBook")),
        "priceToSalesTrailing12Months": _safe_float(info.get("priceToSalesTrailing12Months")),
        "enterpriseToEbitda": _safe_float(info.get("enterpriseToEbitda")),
        "dividendYield": div_yield_raw,
        "exDividendDate": _ts_to_iso_date(info.get("exDividendDate")),
        "trailingEps": _safe_float(info.get("trailingEps")),
        "forwardEps": _safe_float(info.get("forwardEps")),
        "revenueGrowth": _safe_float(info.get("revenueGrowth")),
        "operatingMargins": _safe_float(info.get("operatingMargins")),
        "profitMargins": _safe_float(info.get("profitMargins")),
        "returnOnEquity": _safe_float(info.get("returnOnEquity")),
        "returnOnAssets": _safe_float(info.get("returnOnAssets")),
        "freeCashflow": _safe_float(info.get("freeCashflow")),
        "marketCap": _safe_float(info.get("marketCap")),
        "debtToEquity": _safe_float(info.get("debtToEquity")),
        "currentRatio": _safe_float(info.get("currentRatio")),
        "sharesOutstanding": _safe_float(info.get("sharesOutstanding")),
        "beta": _safe_float(info.get("beta")),
        "shortPercentOfFloat": (lambda v: round(v / 100.0, 6) if (v is not None and v > 1.0) else v)(_safe_float(info.get("shortPercentOfFloat"))),
        "shortRatio": _safe_float(info.get("shortRatio")),
        "nextEarningsDate": _extract_next_earnings_date(ticker, info),
        "news": news,
    }


def main() -> int:
    try:
        import yfinance as yf
    except ImportError:
        print("[ERROR] yfinance is not installed. Run: pip install yfinance")
        return 1

    swing_syms = load_swing_symbols()
    if not swing_syms:
        print("[ERROR] No Swing symbols found in config/tickers_swing.json")
        return 1

    print(f"[INFO] Collecting yfinance research snapshot for {len(swing_syms)} Swing symbols ...")
    symbols_out: dict[str, dict[str, Any]] = {}
    ok_cnt = 0
    failed: list[str] = []

    for idx, sym in enumerate(swing_syms, 1):
        last_exc: Exception | None = None
        for attempt in range(2):
            try:
                symbols_out[sym] = fetch_symbol_research(yf, sym)
                ok_cnt += 1
                last_exc = None
                break
            except Exception as exc:
                last_exc = exc
                if attempt == 0:
                    time.sleep(0.5)
        if last_exc is not None:
            failed.append(sym)
            print(f"[WARN] research fetch failed {sym} ({last_exc}) [{idx}/{len(swing_syms)}]")
        time.sleep(SLEEP_SEC)

    # Minimum-count overwrite guard: never clobber a healthy snapshot with a partial/0-ticker run
    existing_cnt = 0
    if OUT_PATH.exists():
        try:
            prev = json.loads(OUT_PATH.read_text(encoding="utf-8"))
            existing_cnt = int(prev.get("symbol_count") or len(prev.get("symbols") or {}))
        except Exception:
            existing_cnt = 0

    min_required = max(1, int(len(swing_syms) * 0.5)) if existing_cnt >= int(len(swing_syms) * 0.5) else 1
    if ok_cnt == 0 or (existing_cnt > 0 and ok_cnt < min_required):
        print(
            f"[GUARD] Kept existing research snapshot (existing={existing_cnt}, new_ok={ok_cnt}, "
            f"min_required={min_required})."
        )
        print(f"[SUMMARY] Research collect aborted by guard: ok={ok_cnt}, failed={len(failed)} / {len(swing_syms)}")
        return 0

    payload = {
        "generated_at_utc": datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "yfinance",
        "symbol_count": ok_cnt,
        "target_count": len(swing_syms),
        "symbols": symbols_out,
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = OUT_PATH.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp_path, OUT_PATH)
    size_kb = OUT_PATH.stat().st_size / 1024.0
    print(f"[RESEARCH] Saved {ok_cnt} / {len(swing_syms)} swing symbols -> {OUT_PATH} ({size_kb:.1f} KB, failed={len(failed)})")
    print(f"[SUMMARY] Research collect complete: ok={ok_cnt}, failed={len(failed)} / {len(swing_syms)}")
    if failed:
        print(f"[WARN] Failed research symbols ({len(failed)}): {', '.join(failed[:30])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
