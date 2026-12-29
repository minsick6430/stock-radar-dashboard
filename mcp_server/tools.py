"""4 strictly read-only MCP tool implementations for stock-radar-dashboard (Minsik 100).

Every tool response includes:
  - ``as_of_date``
  - ``updated_at_kst``
  - ``source_backend``
  - ``data_caveats`` (including concise investment-info disclaimer)
  - ``truncated``
"""
from __future__ import annotations

from typing import Any

import pandas as pd

from .loader import StockSnapshotLoader, normalize_symbol, safe_float, safe_int

DEFAULT_MAX_ROWS = 20
MAX_ROWS_HARD_CAP = 50
DEFAULT_BARS_LIMIT = 20
MAX_BARS_LIMIT = 60
BRIEF_EXCERPT_LIMIT = 1200

ALLOWED_SORT_COLUMNS: tuple[str, ...] = (
    "drawdown_52w_pct",
    "vol_20d_ann_pct",
    "vol_ratio_20d",
    "daily_return_pct",
    "close",
)

DECISION_KO: dict[str, str] = {
    "PLAN_BUY": "매수 검토",
    "CAPPED": "상한 보류",
    "SKIP": "관망",
    "BLOCKED": "차단",
    "NO_DATA": "데이터 부족",
}

DECISION_RANK: dict[str, int] = {
    "PLAN_BUY": 0,
    "CAPPED": 1,
    "BLOCKED": 2,
    "SKIP": 3,
    "NO_DATA": 4,
}

KO_TO_DECISION: dict[str, str] = {v: k for k, v in DECISION_KO.items()}


def clamp_max_rows(val: int | None, default: int = DEFAULT_MAX_ROWS, cap: int = MAX_ROWS_HARD_CAP) -> tuple[int, bool]:
    """Clamp requested row limit to ``[1, cap]``."""
    raw = default if val is None else int(val)
    if raw < 1:
        return 1, False
    if raw > cap:
        return cap, True
    return raw, False


def _normalize_decision_filter(decision: str | None) -> str | None:
    if not decision:
        return None
    raw = str(decision).strip()
    if not raw:
        return None
    upper = raw.upper()
    if upper in DECISION_KO:
        return upper
    return KO_TO_DECISION.get(raw, upper)


def _evaluation_map(paper_plan: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    evals = paper_plan.get("evaluations")
    if not isinstance(evals, list):
        return out
    for row in evals:
        if not isinstance(row, dict):
            continue
        sym = normalize_symbol(str(row.get("symbol") or ""))
        if not sym:
            continue
        code = str(row.get("decision") or "SKIP").strip().upper()
        out[sym] = {
            "symbol": sym,
            "decision": code,
            "decision_ko": DECISION_KO.get(code, code),
            "close": safe_float(row.get("close")),
            "drawdown_52w_pct": safe_float(row.get("drawdown_52w_pct")),
            "reason": str(row.get("reason") or "").strip(),
        }
    return out


def _decision_counts(eval_map: dict[str, dict[str, Any]]) -> dict[str, int]:
    counts = {code: 0 for code in ("PLAN_BUY", "CAPPED", "SKIP", "BLOCKED", "NO_DATA")}
    for entry in eval_map.values():
        code = entry["decision"]
        counts[code] = counts.get(code, 0) + 1
    return counts


def _round_opt(val: Any, digits: int = 2) -> float | None:
    num = safe_float(val)
    return round(num, digits) if num is not None else None


def get_market_status_and_sectors(
    include_sectors: bool = True,
    sector: str | None = None,
    loader: StockSnapshotLoader | None = None,
) -> dict[str, Any]:
    """Tool 1: 스냅샷 수집 상태, 환율(USD/KRW), 판정 분포, 섹터별 요약 조회 (읽기 전용)."""
    ldr = loader or StockSnapshotLoader()
    meta = ldr.load_snapshot_meta()
    last_run = ldr.load_last_run_status()
    ind_df = ldr.load_indicators()
    paper_plan = ldr.load_paper_plan()
    research = ldr.load_research_snapshot()
    sym_meta = ldr.load_symbol_metadata()
    files_present = ldr.list_present_files()

    eval_map = _evaluation_map(paper_plan)
    dec_counts = _decision_counts(eval_map)

    caveats: list[str] = []
    if not files_present.get("indicators_latest.csv"):
        caveats.append("indicators_latest.csv 파일이 없어 지표·섹터 집계가 제한됩니다.")
    if not sym_meta:
        caveats.append("config/tickers_swing.json 또는 swing_sectors.json이 없어 섹터명이 미분류(Unclassified)로 표시될 수 있습니다.")

    sectors_out: list[dict[str, Any]] = []
    truncated = False
    if include_sectors and not ind_df.empty and "symbol" in ind_df.columns:
        work = ind_df.copy()
        work["_sector"] = work["symbol"].map(
            lambda s: (sym_meta.get(s) or {}).get("sector") or "미분류"
        )
        if sector and str(sector).strip():
            target_sec = str(sector).strip()
            work = work[work["_sector"] == target_sec]

        if not work.empty:
            for sec_name, grp in work.groupby("_sector", sort=True):
                dd_s = pd.to_numeric(grp["drawdown_52w_pct"], errors="coerce").dropna() if "drawdown_52w_pct" in grp.columns else pd.Series(dtype=float)
                vol_s = pd.to_numeric(grp["vol_20d_ann_pct"], errors="coerce").dropna() if "vol_20d_ann_pct" in grp.columns else pd.Series(dtype=float)
                ret_s = pd.to_numeric(grp["daily_return_pct"], errors="coerce").dropna() if "daily_return_pct" in grp.columns else pd.Series(dtype=float)

                deepest_sym = None
                deepest_dd = None
                if not dd_s.empty:
                    idx = dd_s.idxmin()
                    deepest_sym = str(grp.loc[idx, "symbol"])
                    deepest_dd = _round_opt(dd_s.loc[idx], 2)

                buy_cnt = sum(
                    1
                    for s in grp["symbol"].tolist()
                    if (eval_map.get(s) or {}).get("decision") == "PLAN_BUY"
                )
                sectors_out.append(
                    {
                        "sector": str(sec_name),
                        "symbol_count": int(len(grp)),
                        "buy_review_count": buy_cnt,
                        "avg_drawdown_52w_pct": _round_opt(dd_s.mean(), 2) if not dd_s.empty else None,
                        "avg_vol_20d_ann_pct": _round_opt(vol_s.mean(), 2) if not vol_s.empty else None,
                        "avg_daily_return_pct": _round_opt(ret_s.mean(), 2) if not ret_s.empty else None,
                        "deepest_symbol": deepest_sym,
                        "deepest_drawdown_52w_pct": deepest_dd,
                    }
                )
            sectors_out.sort(key=lambda r: (r["avg_drawdown_52w_pct"] is None, r["avg_drawdown_52w_pct"] if r["avg_drawdown_52w_pct"] is not None else 999.0))

    research_symbols = research.get("symbols") if isinstance(research.get("symbols"), dict) else {}
    ticker_count = safe_int(meta.get("ticker_count"))
    if ticker_count is None:
        ticker_count = int(len(ind_df)) if not ind_df.empty else 0

    env = ldr.get_envelope(truncated=truncated, extra_caveats=caveats)
    return {
        **env,
        "overall_status": str(last_run.get("overall_status") or ("OK" if files_present.get("indicators_latest.csv") else "MISSING_DATA")).upper(),
        "snapshot_source": meta.get("source"),
        "ticker_count": ticker_count,
        "indicator_rows": int(len(ind_df)),
        "bar_rows": safe_int(meta.get("bar_rows")) or 0,
        "filings_rows": safe_int(meta.get("filings_rows")) or 0,
        "research_symbol_count": safe_int(research.get("symbol_count")) or len(research_symbols),
        "research_target_count": safe_int(research.get("target_count")),
        "usd_krw": safe_float(meta.get("usd_krw")),
        "fx_date": meta.get("fx_date"),
        "fx_source": meta.get("fx_source"),
        "decision_counts": dec_counts,
        "files_present": files_present,
        "sectors": sectors_out,
    }


def get_ticker_snapshot(
    symbol: str,
    bars_limit: int = DEFAULT_BARS_LIMIT,
    include_research: bool = True,
    include_filings: bool = True,
    loader: StockSnapshotLoader | None = None,
) -> dict[str, Any]:
    """Tool 2: 단일 티커의 지표·스윙 판정·최근 일봉·리서치·SEC 공시 스냅샷 조회 (읽기 전용)."""
    ldr = loader or StockSnapshotLoader()
    norm = normalize_symbol(symbol)
    if not norm:
        env = ldr.get_envelope(truncated=False, extra_caveats=["유효한 티커 심볼이 필요합니다."])
        return {**env, "symbol": "", "found": False, "error": "symbol must not be empty"}

    alt = norm.replace("-", ".") if "-" in norm else norm.replace(".", "-")
    clamped_bars = max(0, min(int(bars_limit), MAX_BARS_LIMIT))
    truncated = int(bars_limit) > MAX_BARS_LIMIT

    ind_df = ldr.load_indicators()
    ind_row: dict[str, Any] | None = None
    if not ind_df.empty and "symbol" in ind_df.columns:
        matched = ind_df[ind_df["symbol"].isin({norm, alt})]
        if not matched.empty:
            r = matched.iloc[0]
            canonical = str(r.get("symbol") or norm)
            ind_row = {
                "symbol": canonical,
                "close": _round_opt(r.get("close"), 4),
                "daily_return_pct": _round_opt(r.get("daily_return_pct"), 2),
                "vol_20d_ann_pct": _round_opt(r.get("vol_20d_ann_pct"), 2),
                "vol_ratio_20d": _round_opt(r.get("vol_ratio_20d"), 2),
                "drawdown_52w_pct": _round_opt(r.get("drawdown_52w_pct"), 2),
                "bars_count": safe_int(r.get("bars_count")),
            }
            norm = canonical

    paper_plan = ldr.load_paper_plan()
    eval_map = _evaluation_map(paper_plan)
    evaluation = eval_map.get(norm) or eval_map.get(alt)

    sym_meta = ldr.load_symbol_metadata()
    meta_info = sym_meta.get(norm) or sym_meta.get(alt) or {}

    bars_df = ldr.load_bars(symbol=norm)
    high_52w: float | None = None
    low_52w: float | None = None
    recent_bars: list[dict[str, Any]] = []
    if not bars_df.empty:
        win = bars_df.tail(252)
        if "high" in win.columns:
            high_s = pd.to_numeric(win["high"], errors="coerce").dropna()
            if not high_s.empty:
                high_52w = _round_opt(high_s.max(), 4)
        if "low" in win.columns:
            low_s = pd.to_numeric(win["low"], errors="coerce").dropna()
            if not low_s.empty:
                low_52w = _round_opt(low_s.min(), 4)
        if clamped_bars > 0:
            if len(bars_df) > clamped_bars:
                truncated = True
            for _, br in bars_df.tail(clamped_bars).iterrows():
                recent_bars.append(
                    {
                        "date": str(br.get("date") or "")[:10],
                        "open": _round_opt(br.get("open"), 4),
                        "high": _round_opt(br.get("high"), 4),
                        "low": _round_opt(br.get("low"), 4),
                        "close": _round_opt(br.get("close"), 4),
                        "volume": safe_float(br.get("volume")),
                    }
                )

    research_entry: dict[str, Any] | None = None
    if include_research:
        res_raw = ldr.load_research_snapshot()
        symbols_dict = res_raw.get("symbols") if isinstance(res_raw.get("symbols"), dict) else {}
        found_res = symbols_dict.get(norm) or symbols_dict.get(alt)
        if isinstance(found_res, dict):
            research_entry = {
                "analystBuy": found_res.get("analystBuy"),
                "analystHold": found_res.get("analystHold"),
                "analystSell": found_res.get("analystSell"),
                "analystTotal": found_res.get("analystTotal"),
                "analystBuyPct": found_res.get("analystBuyPct"),
                "targetLow": found_res.get("targetLow"),
                "targetMean": found_res.get("targetMean"),
                "targetHigh": found_res.get("targetHigh"),
                "upgrades30d": found_res.get("upgrades30d"),
                "downgrades30d": found_res.get("downgrades30d"),
                "earningsSurprises": (found_res.get("earningsSurprises") or [])[:4],
                "trailingPE": found_res.get("trailingPE"),
                "forwardPE": found_res.get("forwardPE"),
                "pegRatio": found_res.get("pegRatio"),
                "priceToBook": found_res.get("priceToBook"),
                "dividendYield": found_res.get("dividendYield"),
                "exDividendDate": found_res.get("exDividendDate"),
                "returnOnEquity": found_res.get("returnOnEquity"),
                "returnOnAssets": found_res.get("returnOnAssets"),
                "freeCashflow": found_res.get("freeCashflow"),
                "revenueGrowth": found_res.get("revenueGrowth"),
                "operatingMargins": found_res.get("operatingMargins"),
                "profitMargins": found_res.get("profitMargins"),
                "marketCap": found_res.get("marketCap"),
                "debtToEquity": found_res.get("debtToEquity"),
                "beta": found_res.get("beta"),
                "shortPercentOfFloat": found_res.get("shortPercentOfFloat"),
                "nextEarningsDate": found_res.get("nextEarningsDate"),
                "news": (found_res.get("news") or [])[:5],
            }

    filings_out: list[dict[str, Any]] = []
    if include_filings:
        filings_df = ldr.load_filings(symbol=norm)
        if not filings_df.empty:
            if len(filings_df) > 10:
                truncated = True
            for _, fr in filings_df.head(10).iterrows():
                url_val = fr.get("sec_url") or fr.get("filing_url") or fr.get("url")
                filings_out.append(
                    {
                        "symbol": str(fr.get("symbol") or norm),
                        "entity_type": str(fr.get("entity_type") or "") if pd.notna(fr.get("entity_type")) else None,
                        "form": str(fr.get("form") or "") if pd.notna(fr.get("form")) else None,
                        "filing_date": str(fr.get("filing_date") or "")[:10] if pd.notna(fr.get("filing_date")) else None,
                        "report_date": str(fr.get("report_date") or "")[:10] if pd.notna(fr.get("report_date")) else None,
                        "primary_doc": str(fr.get("primary_doc") or "") if pd.notna(fr.get("primary_doc")) else None,
                        "sec_url": str(url_val).strip() if pd.notna(url_val) and str(url_val).strip() else None,
                        "items": str(fr.get("items") or "") if pd.notna(fr.get("items")) else None,
                    }
                )

    found = any([ind_row is not None, evaluation is not None, bool(recent_bars), research_entry is not None, bool(filings_out)])
    caveats: list[str] = []
    if not found:
        caveats.append(f"스냅샷에서 티커 '{norm}' 데이터를 찾지 못했습니다.")

    env = ldr.get_envelope(truncated=truncated, extra_caveats=caveats)
    return {
        **env,
        "symbol": norm,
        "found": found,
        "name_ko": meta_info.get("name_ko") or None,
        "sector": meta_info.get("sector") or None,
        "indicators": ind_row,
        "evaluation": evaluation,
        "range_52w": {"high_52w": high_52w, "low_52w": low_52w},
        "recent_bars": recent_bars,
        "research": research_entry,
        "filings": filings_out,
    }


def get_ranked_tickers(
    sort_by: str = "drawdown_52w_pct",
    ascending: bool | None = None,
    decision: str | None = None,
    sector: str | None = None,
    max_drawdown_pct: float | None = None,
    min_vol_20d_ann_pct: float | None = None,
    min_vol_ratio_20d: float | None = None,
    max_rows: int = DEFAULT_MAX_ROWS,
    loader: StockSnapshotLoader | None = None,
) -> dict[str, Any]:
    """Tool 3: 지표·판정·섹터 조건 기반 종목 랭킹/필터 조회 (max_rows 1..50 제한, 읽기 전용)."""
    ldr = loader or StockSnapshotLoader()
    clamped_limit, capped_flag = clamp_max_rows(max_rows, default=DEFAULT_MAX_ROWS, cap=MAX_ROWS_HARD_CAP)

    sort_col = str(sort_by or "drawdown_52w_pct").strip()
    caveats: list[str] = []
    if sort_col not in ALLOWED_SORT_COLUMNS:
        caveats.append(f"지원하지 않는 sort_by='{sort_col}' 이어서 'drawdown_52w_pct' 기준으로 정렬했습니다.")
        sort_col = "drawdown_52w_pct"

    asc = (sort_col == "drawdown_52w_pct") if ascending is None else bool(ascending)
    dec_filter = _normalize_decision_filter(decision)
    sec_filter = str(sector).strip() if sector and str(sector).strip() else None

    ind_df = ldr.load_indicators()
    eval_map = _evaluation_map(ldr.load_paper_plan())
    sym_meta = ldr.load_symbol_metadata()

    if ind_df.empty:
        env = ldr.get_envelope(truncated=False, extra_caveats=caveats + ["indicators_latest.csv 데이터가 비어 있거나 존재하지 않습니다."])
        return {
            **env,
            "filters": {
                "sort_by": sort_col,
                "ascending": asc,
                "decision": dec_filter,
                "sector": sec_filter,
                "max_drawdown_pct": max_drawdown_pct,
                "min_vol_20d_ann_pct": min_vol_20d_ann_pct,
                "min_vol_ratio_20d": min_vol_ratio_20d,
                "max_rows": clamped_limit,
            },
            "total_matched": 0,
            "returned_count": 0,
            "rows": [],
        }

    work = ind_df.copy()
    work["_sector"] = work["symbol"].map(lambda s: (sym_meta.get(s) or {}).get("sector") or "미분류")
    work["_name_ko"] = work["symbol"].map(lambda s: (sym_meta.get(s) or {}).get("name_ko") or None)
    work["_decision"] = work["symbol"].map(lambda s: (eval_map.get(s) or {}).get("decision") or "SKIP")
    work["_reason"] = work["symbol"].map(lambda s: (eval_map.get(s) or {}).get("reason") or "")

    if dec_filter:
        work = work[work["_decision"] == dec_filter]
    if sec_filter:
        work = work[work["_sector"] == sec_filter]
    if max_drawdown_pct is not None and "drawdown_52w_pct" in work.columns:
        work = work[pd.to_numeric(work["drawdown_52w_pct"], errors="coerce") <= float(max_drawdown_pct)]
    if min_vol_20d_ann_pct is not None and "vol_20d_ann_pct" in work.columns:
        work = work[pd.to_numeric(work["vol_20d_ann_pct"], errors="coerce") >= float(min_vol_20d_ann_pct)]
    if min_vol_ratio_20d is not None and "vol_ratio_20d" in work.columns:
        work = work[pd.to_numeric(work["vol_ratio_20d"], errors="coerce") >= float(min_vol_ratio_20d)]

    if sort_col in work.columns:
        work = work.sort_values(sort_col, ascending=asc, na_position="last")

    total_matched = int(len(work))
    truncated = capped_flag or (total_matched > clamped_limit)
    rows_out: list[dict[str, Any]] = []
    for _, r in work.head(clamped_limit).iterrows():
        dec_code = str(r.get("_decision") or "SKIP")
        rows_out.append(
            {
                "symbol": str(r.get("symbol") or ""),
                "name_ko": r.get("_name_ko"),
                "sector": str(r.get("_sector") or "미분류"),
                "close": _round_opt(r.get("close"), 4),
                "daily_return_pct": _round_opt(r.get("daily_return_pct"), 2),
                "drawdown_52w_pct": _round_opt(r.get("drawdown_52w_pct"), 2),
                "vol_20d_ann_pct": _round_opt(r.get("vol_20d_ann_pct"), 2),
                "vol_ratio_20d": _round_opt(r.get("vol_ratio_20d"), 2),
                "bars_count": safe_int(r.get("bars_count")),
                "decision": dec_code,
                "decision_ko": DECISION_KO.get(dec_code, dec_code),
                "reason": str(r.get("_reason") or ""),
            }
        )

    env = ldr.get_envelope(truncated=truncated, extra_caveats=caveats)
    return {
        **env,
        "filters": {
            "sort_by": sort_col,
            "ascending": asc,
            "decision": dec_filter,
            "sector": sec_filter,
            "max_drawdown_pct": max_drawdown_pct,
            "min_vol_20d_ann_pct": min_vol_20d_ann_pct,
            "min_vol_ratio_20d": min_vol_ratio_20d,
            "max_rows": clamped_limit,
        },
        "total_matched": total_matched,
        "returned_count": len(rows_out),
        "rows": rows_out,
    }


def get_signals_and_filings_summary(
    decision_filter: str | None = None,
    include_recent_filings: bool = True,
    include_brief_excerpt: bool = True,
    max_rows: int = DEFAULT_MAX_ROWS,
    loader: StockSnapshotLoader | None = None,
) -> dict[str, Any]:
    """Tool 4: 스윙 판정(PLAN_BUY/CAPPED)·전략 비교·최신 SEC 공시·데일리 브리핑 요약 조회 (읽기 전용)."""
    ldr = loader or StockSnapshotLoader()
    clamped_limit, capped_flag = clamp_max_rows(max_rows, default=DEFAULT_MAX_ROWS, cap=MAX_ROWS_HARD_CAP)
    dec_filter = _normalize_decision_filter(decision_filter)

    paper_plan = ldr.load_paper_plan()
    eval_map = _evaluation_map(paper_plan)
    dec_counts = _decision_counts(eval_map)
    sym_meta = ldr.load_symbol_metadata()

    signals_all = list(eval_map.values())
    if dec_filter:
        signals_filtered = [r for r in signals_all if r["decision"] == dec_filter]
    else:
        highlighted = [r for r in signals_all if r["decision"] in {"PLAN_BUY", "CAPPED", "BLOCKED"}]
        signals_filtered = highlighted if highlighted else signals_all

    signals_filtered.sort(
        key=lambda r: (
            DECISION_RANK.get(r["decision"], 9),
            r["drawdown_52w_pct"] is None,
            r["drawdown_52w_pct"] if r["drawdown_52w_pct"] is not None else 999.0,
            r["symbol"],
        )
    )

    truncated = capped_flag or (len(signals_filtered) > clamped_limit)
    signals_out: list[dict[str, Any]] = []
    for r in signals_filtered[:clamped_limit]:
        meta_info = sym_meta.get(r["symbol"]) or {}
        signals_out.append(
            {
                **r,
                "name_ko": meta_info.get("name_ko") or None,
                "sector": meta_info.get("sector") or "미분류",
            }
        )

    rule_comp_raw = ldr.load_rule_comparison()
    rule_summary: dict[str, Any] | list[Any] | None = None
    if isinstance(rule_comp_raw, dict):
        rule_summary = {}
        for k, v in rule_comp_raw.items():
            if isinstance(v, list):
                rule_summary[k] = v[:clamped_limit]
                if len(v) > clamped_limit:
                    truncated = True
            else:
                rule_summary[k] = v
    elif isinstance(rule_comp_raw, list):
        rule_summary = rule_comp_raw[:clamped_limit]
        if len(rule_comp_raw) > clamped_limit:
            truncated = True

    recent_filings: list[dict[str, Any]] = []
    if include_recent_filings:
        filings_df = ldr.load_filings()
        if not filings_df.empty:
            if len(filings_df) > clamped_limit:
                truncated = True
            for _, fr in filings_df.head(clamped_limit).iterrows():
                sym = str(fr.get("symbol") or "")
                url_val = fr.get("sec_url") or fr.get("filing_url") or fr.get("url")
                recent_filings.append(
                    {
                        "symbol": sym,
                        "name_ko": (sym_meta.get(sym) or {}).get("name_ko") or None,
                        "form": str(fr.get("form") or "") if pd.notna(fr.get("form")) else None,
                        "filing_date": str(fr.get("filing_date") or "")[:10] if pd.notna(fr.get("filing_date")) else None,
                        "report_date": str(fr.get("report_date") or "")[:10] if pd.notna(fr.get("report_date")) else None,
                        "sec_url": str(url_val).strip() if pd.notna(url_val) and str(url_val).strip() else None,
                        "items": str(fr.get("items") or "") if pd.notna(fr.get("items")) else None,
                    }
                )

    brief_excerpt: str | None = None
    if include_brief_excerpt:
        brief_text = ldr.load_morning_brief()
        if brief_text:
            if len(brief_text) > BRIEF_EXCERPT_LIMIT:
                brief_excerpt = brief_text[:BRIEF_EXCERPT_LIMIT].rstrip() + "..."
                truncated = True
            else:
                brief_excerpt = brief_text

    env = ldr.get_envelope(truncated=truncated)
    return {
        **env,
        "decision_filter": dec_filter,
        "decision_counts": dec_counts,
        "total_signals_matched": len(signals_filtered),
        "signals": signals_out,
        "rule_comparison": rule_summary,
        "recent_filings": recent_filings,
        "morning_brief_excerpt": brief_excerpt,
    }
