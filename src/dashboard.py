"""Stock Radar v3.2 — Warm Ivory & Espresso Bento Edition (PC 메인 앱).

특징:
- Warm Ivory & Espresso 에디토리얼 웰스 팔레트 (#F6F2EA / #FFFDF9 / #2C6E49 / #A67C52)
- 화면에는 한국어 종목명만 깔끔하게 노출, 영문 티커는 마우스 오버(툴팁)로 표시
- 실시간 USD/KRW 환율 연동 및 상단 KRW / USD 토글 스위치 (기본값 KRW)
- 1스크린 벤토 홈: 오늘의 브리핑 요약(01·02·03) + 장기 코어 낙폭 TOP 5(60%) + 스윙 매수 검토(40%)
- 5종 Plotly 인터랙티브 차트 전체 유지 및 톤 통일
- 로컬(market.db / data/processed/) 및 클라우드(data/cloud/) 자동 호환
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import html
import json
import sqlite3
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.request import Request, urlopen

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

# ---------------------------------------------------------------------------
# 경로 및 상수
# ---------------------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parent.parent
BARS_SNAPSHOT_NAME = "bars_daily_snapshot.csv"
KST = timezone(timedelta(hours=9))

# Warm Ivory & Espresso 팔레트
BG_CANVAS_TOP = "#F8F5EF"
BG_CANVAS_BOT = "#F4EFE6"
BG_CARD = "#FFFDF9"
BORDER_HAIRLINE = "#E2DBD0"
INK_CHARCOAL = "#1F2421"
TEXT_MUTED = "#6B665D"
FOREST_GREEN = "#2C6E49"
BRONZE_AMBER = "#A67C52"
CLAY_DOWN = "#9C4A3F"
SLATE_LINE = "#5C6B73"

# 24종목 한국어 표시명 (화면은 한국어명 전용, 영문 티커는 호버로 노출)
TICKER_NAMES_KO: dict[str, str] = {
    # 장기 코어 (11)
    "VOO": "S&P 500 ETF",
    "QQQM": "나스닥 100 ETF",
    "NVDA": "엔비디아",
    "SCHD": "미국 배당 ETF",
    "JEPQ": "나스닥 커버드콜",
    "GLD": "금 ETF",
    "VEU": "미국 제외 글로벌",
    "PAVE": "미국 인프라 ETF",
    "URA": "우라늄 ETF",
    "NASA": "우주 혁신 ETF",
    "CPNG": "쿠팡",
    # 스윙 실험 (13)
    "MSFT": "마이크로소프트",
    "AMZN": "아마존",
    "AMD": "AMD",
    "AVGO": "브로드컴",
    "UNP": "유니온 퍼시픽",
    "CAT": "캐터필러",
    "BRK.B": "버크셔 해서웨이 B",
    "LLY": "일라이 릴리",
    "JNJ": "존슨앤드존슨",
    "XOM": "엑슨모빌",
    "WMT": "월마트",
    "IWM": "러셀 2000 ETF",
    "TLT": "미국 20년+ 국채",
}

DECISION_KO = {
    "PLAN_BUY": "매수 검토",
    "CAPPED": "한도 보류",
    "BLOCKED": "제외",
    "SKIP": "관망",
}
DECISION_COLORS = {
    "매수 검토": "#23533A",
    "한도 보류": "#8C5E26",
    "제외": "#8C3B32",
    "관망": "#6B665D",
}
DECISION_BG = {
    "매수 검토": "#E6F0EA",
    "한도 보류": "#F5ECDC",
    "제외": "#F4E4E2",
    "관망": "#EFECE6",
}
GROUP_COLORS = {
    "장기 코어": INK_CHARCOAL,
    "스윙 실험": FOREST_GREEN,
    "공통": BRONZE_AMBER,
    "기타": TEXT_MUTED,
}
PRESET_KO = {
    "conservative": "보수형",
    "baseline": "기본형",
    "active": "적극형",
}
HISTORY_KO = {
    "ok": "정상",
    "short_history": "상장 단기",
    "missing": "자료 없음",
}
STATUS_KO = {
    "OK": "정상",
    "PARTIAL": "일부 지연",
    "WARN": "확인 필요",
    "FAILED": "수집 실패",
}
ENTITY_KO = {
    "equity": "기업",
    "operating_company": "기업",
    "grantor_trust": "실물 신탁",
    "etf": "ETF",
    "umbrella_trust": "ETF",
}

SERIES_PALETTE = [
    FOREST_GREEN,
    INK_CHARCOAL,
    BRONZE_AMBER,
    CLAY_DOWN,
    "#4A6D7C",
    "#7D6B5D",
    "#3E5C4A",
    "#8E8A80",
]

LOOKBACK_DAYS = {
    "1개월": 31,
    "3개월": 92,
    "6개월": 183,
    "1년": 366,
    "전체": None,
}

CUSTOM_CSS = f"""
<style>
.stApp {{ background: linear-gradient(180deg, {BG_CANVAS_TOP} 0%, {BG_CANVAS_BOT} 100%); color: {INK_CHARCOAL}; }}
.block-container {{ padding-top: 3.8rem; padding-bottom: 2.6rem; max-width: 1240px; }}
.sr-brand-title {{ font-size: 1.62rem; font-weight: 800; color: {INK_CHARCOAL}; letter-spacing: -0.02em; line-height: 1.15; margin: 0; font-family: Georgia, "Noto Serif KR", serif; }}
.sr-brand-meta {{ font-size: 0.80rem; color: {TEXT_MUTED}; font-weight: 500; margin-top: 3px; font-variant-numeric: tabular-nums; }}
.sr-bento {{ background: {BG_CARD}; border: 1px solid {BORDER_HAIRLINE}; border-radius: 14px; box-shadow: 0 4px 16px rgba(31, 36, 33, 0.04); padding: 18px 22px; margin-bottom: 14px; }}
.sr-bento-title {{ font-size: 0.98rem; font-weight: 700; color: {INK_CHARCOAL}; margin: 0 0 12px 0; display: flex; align-items: center; justify-content: space-between; }}
.sr-bento-sub {{ font-size: 0.76rem; font-weight: 600; color: {TEXT_MUTED}; }}
.sr-brief-row {{ display: flex; align-items: flex-start; gap: 11px; padding: 7px 0; border-bottom: 1px solid #EFEAE0; font-size: 0.92rem; line-height: 1.58; color: {INK_CHARCOAL}; }}
.sr-brief-row:last-child {{ border-bottom: none; padding-bottom: 2px; }}
.sr-num-dot {{ flex: 0 0 auto; width: 24px; height: 24px; border-radius: 999px; background: #F5ECDC; color: {BRONZE_AMBER}; border: 1px solid #E8D8BC; font-size: 0.72rem; font-weight: 800; display: inline-flex; align-items: center; justify-content: center; font-variant-numeric: tabular-nums; margin-top: 1px; }}
.sr-swing-row {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 9px 0; border-bottom: 1px solid #EFEAE0; font-variant-numeric: tabular-nums; }}
.sr-swing-row:last-child {{ border-bottom: none; padding-bottom: 2px; }}
.sr-swing-name {{ font-size: 0.90rem; font-weight: 700; color: {INK_CHARCOAL}; }}
.sr-swing-sub {{ font-size: 0.78rem; color: {TEXT_MUTED}; margin-top: 1px; }}
.sr-pill {{ display: inline-flex; align-items: center; padding: 3px 9px; border-radius: 999px; font-size: 0.74rem; font-weight: 700; white-space: nowrap; font-variant-numeric: tabular-nums; }}
.sr-badge-grid {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 16px; }}
.sr-stat-card {{ background: {BG_CARD}; border: 1px solid {BORDER_HAIRLINE}; border-radius: 14px; box-shadow: 0 4px 16px rgba(31, 36, 33, 0.04); padding: 14px 18px; }}
.sr-stat-label {{ font-size: 0.78rem; font-weight: 600; color: {TEXT_MUTED}; margin-bottom: 4px; }}
.sr-stat-val {{ font-size: 1.38rem; font-weight: 800; font-variant-numeric: tabular-nums; line-height: 1.15; }}
.sr-mini-grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin-bottom: 12px; }}
.sr-mini-card {{ background: #FAF7F1; border: 1px solid {BORDER_HAIRLINE}; border-radius: 12px; padding: 12px 14px; }}
.sr-mini-title {{ font-size: 0.88rem; font-weight: 700; color: {INK_CHARCOAL}; margin: 0 0 6px 0; }}
.sr-mini-sub {{ font-size: 0.76rem; font-weight: 700; color: {BRONZE_AMBER}; margin: 8px 0 4px 0; }}
.sr-mini-row {{ display: flex; justify-content: space-between; align-items: center; padding: 4px 0; border-bottom: 1px solid #ECE6DA; font-size: 0.82rem; font-variant-numeric: tabular-nums; }}
.sr-mini-row:last-child {{ border-bottom: none; }}
.sr-brief-link {{ color: {FOREST_GREEN}; text-decoration: none; font-weight: 600; font-size: 0.80rem; }}
.sr-muted {{ font-size: 0.82rem; color: {TEXT_MUTED}; }}
.sr-section-title {{ font-size: 0.96rem; font-weight: 700; color: {INK_CHARCOAL}; margin: 14px 0 8px 0; }}
.sr-footer {{ margin-top: 26px; padding-top: 12px; border-top: 1px solid {BORDER_HAIRLINE}; font-size: 0.77rem; color: {TEXT_MUTED}; }}
div[data-testid="stTabs"] button[role="tab"] {{ font-weight: 600; font-size: 0.92rem; color: {TEXT_MUTED}; padding: 10px 18px; }}
div[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {{ color: {FOREST_GREEN}; border-bottom-color: {FOREST_GREEN}; }}
div[data-testid="stVerticalBlockBorderWrapper"] {{ background: {BG_CARD}; border: 1px solid {BORDER_HAIRLINE} !important; border-radius: 14px !important; box-shadow: 0 4px 16px rgba(31, 36, 33, 0.04); padding: 12px 16px 6px 16px !important; }}
div[data-testid="stDataFrame"] {{ background: {BG_CARD}; border: 1px solid {BORDER_HAIRLINE}; border-radius: 12px; box-shadow: 0 3px 12px rgba(31, 36, 33, 0.03); font-variant-numeric: tabular-nums; }}
div[data-testid="stExpander"] {{ background: {BG_CARD}; border: 1px solid {BORDER_HAIRLINE}; border-radius: 12px; box-shadow: 0 2px 8px rgba(31, 36, 33, 0.03); margin-bottom: 14px; }}
div[data-testid="stRadio"] > div[role="radiogroup"] {{ gap: 6px; }}
@media (max-width: 860px) {{ .sr-badge-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} .sr-mini-grid {{ grid-template-columns: 1fr; }} }}
</style>
"""


# ---------------------------------------------------------------------------
# 종목명 & 통화 포맷 헬퍼
# ---------------------------------------------------------------------------
def ko_name(symbol: str) -> str:
    sym = str(symbol or "").strip().upper()
    return TICKER_NAMES_KO.get(sym, sym)


def ko_span(symbol: str, bold: bool = False) -> str:
    """화면에는 한국어명만 노출하고, 마우스 오버 시 영문 티커를 툴팁으로 제공합니다."""
    sym = str(symbol or "").strip().upper()
    name = html.escape(ko_name(sym))
    tip = html.escape(sym)
    inner = f"<b>{name}</b>" if bold else name
    return f'<span title="{tip}" style="cursor:help;">{inner}</span>'


def format_price(usd_price: float | None, currency: str, usd_krw: float | None) -> str:
    if usd_price is None or pd.isna(usd_price):
        return "-"
    val = float(usd_price)
    if currency == "KRW" and usd_krw and usd_krw > 0:
        krw_val = round(val * float(usd_krw), -1)
        return f"{krw_val:,.0f}원"
    return f"${val:,.2f}"


def convert_price(usd_price: float | None, currency: str, usd_krw: float | None) -> float | None:
    if usd_price is None or pd.isna(usd_price):
        return None
    val = float(usd_price)
    if currency == "KRW" and usd_krw and usd_krw > 0:
        return round(val * float(usd_krw), -1)
    return val


def _fetch_live_fx_uncached(timeout_sec: float = 4.0) -> tuple[float | None, str | None]:
    for src_name, url in (
        ("frankfurter", "https://api.frankfurter.app/latest?from=USD&to=KRW"),
        ("open.er-api", "https://open.er-api.com/v6/latest/USD"),
    ):
        try:
            req = Request(url, headers={"User-Agent": "stock-radar-ui/3.2"})
            with urlopen(req, timeout=timeout_sec) as resp:
                if getattr(resp, "status", 200) != 200:
                    continue
                payload = json.loads(resp.read().decode("utf-8"))
            rates = payload.get("rates") if isinstance(payload, dict) else None
            val = rates.get("KRW") if isinstance(rates, dict) else None
            if val is not None:
                fx = round(float(val), 2)
                if 500.0 < fx < 5000.0:
                    return fx, src_name
        except (URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError):
            continue
    return None, None


@st.cache_data(ttl=1800, show_spinner=False)
def _fetch_live_fx_cached() -> tuple[float | None, str | None]:
    return _fetch_live_fx_uncached()


def get_usd_krw_rate(snapshot_meta: dict[str, Any] | None, allow_network: bool = True) -> tuple[float | None, str]:
    """실시간 환율(Frankfurter → open.er-api) 조회 후 snapshot_meta.json 폴백."""
    if allow_network:
        try:
            live_fx, live_src = _fetch_live_fx_cached()
            if live_fx:
                return live_fx, live_src or "live"
        except Exception:
            pass
    meta_fx = (snapshot_meta or {}).get("usd_krw")
    if meta_fx is not None:
        try:
            val = float(meta_fx)
            if 500.0 < val < 5000.0:
                return val, str((snapshot_meta or {}).get("fx_source") or "snapshot")
        except (TypeError, ValueError):
            pass
    return None, "unavailable"


# ---------------------------------------------------------------------------
# 데이터 로더 (로컬 우선, 클라우드 스냅샷 자동 폴백)
# ---------------------------------------------------------------------------
def resolve_data_file(filename: str, base_dir: Path | None = None) -> tuple[Path | None, str]:
    root = base_dir or ROOT_DIR
    proc_path = root / "data" / "processed" / filename
    if proc_path.is_file():
        return proc_path, "local"
    cloud_path = root / "data" / "cloud" / filename
    if cloud_path.is_file():
        return cloud_path, "cloud"
    return None, "missing"


def find_local_market_db(base_dir: Path | None = None) -> Path | None:
    root = base_dir or ROOT_DIR
    for candidate in (root / "data" / "processed" / "market.db", root / "data" / "market.db"):
        if candidate.is_file():
            return candidate
    return None


def load_json_safe(path: Path | None) -> dict[str, Any] | None:
    if path is None or not path.is_file():
        return None
    try:
        with path.open("r", encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def load_csv_safe(path: Path | None) -> pd.DataFrame | None:
    if path is None or not path.is_file():
        return None
    try:
        df = pd.read_csv(path, encoding="utf-8-sig")
        return df if not df.empty else pd.DataFrame(columns=df.columns)
    except Exception:
        return None


def load_watchlist(path: Path) -> list[dict[str, str]]:
    payload = load_json_safe(path)
    if not payload:
        return []
    result: list[dict[str, str]] = []
    for item in payload.get("tickers", []):
        if not isinstance(item, dict):
            continue
        sym = str(item.get("symbol", "")).strip().upper()
        if not sym:
            continue
        role = str(item.get("role") or item.get("role_ko") or "").strip()
        result.append({"symbol": sym, "role": role})
    return result


def load_umbrella_map(base_dir: Path | None = None) -> dict[str, bool]:
    cfg_dir = (base_dir or ROOT_DIR) / "config"
    mapping: dict[str, bool] = {}
    for cfg_name in ("sec_targets.json", "sec_targets_swing.json"):
        payload = load_json_safe(cfg_dir / cfg_name)
        if not payload:
            continue
        for item in payload.get("targets", []):
            if not isinstance(item, dict):
                continue
            sym = str(item.get("symbol", "")).strip().upper()
            if not sym:
                continue
            etype = str(item.get("entity_type", "")).strip().lower()
            if "umbrella_trust" in item:
                mapping[sym] = bool(item["umbrella_trust"])
            elif etype in {"etf", "umbrella_trust"}:
                mapping[sym] = True
            elif etype in {"equity", "operating_company", "grantor_trust"}:
                mapping[sym] = False
    return mapping


def _load_ohlcv_from_sqlite(db_path: Path) -> pd.DataFrame:
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)
        cur = conn.cursor()
        tables = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "bars" not in tables:
            return pd.DataFrame()
        cols = {r[1] for r in cur.execute("PRAGMA table_info(bars)").fetchall()}
        date_col = next((c for c in ("bar_ts_utc", "date", "timestamp") if c in cols), None)
        if not date_col or not {"symbol", "close"}.issubset(cols):
            return pd.DataFrame()
        sel = ["symbol", date_col] + [c for c in ("open", "high", "low", "close", "volume") if c in cols]
        where = "WHERE timeframe = '1Day'" if "timeframe" in cols else ""
        df = pd.read_sql_query(f"SELECT {', '.join(sel)} FROM bars {where} ORDER BY symbol ASC, {date_col} ASC", conn)
        if df.empty and where:
            df = pd.read_sql_query(f"SELECT {', '.join(sel)} FROM bars ORDER BY symbol ASC, {date_col} ASC", conn)
        if df.empty:
            return pd.DataFrame()
        df["symbol"] = df["symbol"].astype(str).str.strip().str.upper()
        df["date"] = pd.to_datetime(df[date_col].astype(str).str[:10], errors="coerce")
        for c in ("open", "high", "low", "close", "volume"):
            if c in df.columns:
                df[c] = pd.to_numeric(df[c], errors="coerce")
            elif c in ("open", "high", "low"):
                df[c] = df["close"]
            else:
                df[c] = 0.0
        return (
            df.dropna(subset=["date", "close"])
            .drop_duplicates(subset=["symbol", "date"], keep="last")
            .sort_values(["symbol", "date"])
            .reset_index(drop=True)
        )
    except sqlite3.Error:
        return pd.DataFrame()
    finally:
        if conn is not None:
            conn.close()


def load_ohlcv_with_fallback(base_dir: Path | None = None) -> tuple[pd.DataFrame, str]:
    db_path = find_local_market_db(base_dir)
    if db_path is not None:
        df = _load_ohlcv_from_sqlite(db_path)
        if not df.empty:
            return df, "local"
    snap_path = (base_dir or ROOT_DIR) / "data" / "cloud" / BARS_SNAPSHOT_NAME
    if snap_path.is_file():
        try:
            df = pd.read_csv(snap_path, encoding="utf-8-sig")
            if df.empty or not {"symbol", "date", "close"}.issubset(df.columns):
                return pd.DataFrame(), "missing"
            df["symbol"] = df["symbol"].astype(str).str.strip().str.upper()
            df["date"] = pd.to_datetime(df["date"].astype(str).str[:10], errors="coerce")
            for c in ("open", "high", "low", "close", "volume"):
                if c in df.columns:
                    df[c] = pd.to_numeric(df[c], errors="coerce")
                elif c in ("open", "high", "low"):
                    df[c] = df["close"]
                else:
                    df[c] = 0.0
            return (
                df.dropna(subset=["date", "close"])
                .drop_duplicates(subset=["symbol", "date"], keep="last")
                .sort_values(["symbol", "date"])
                .reset_index(drop=True),
                "cloud",
            )
        except Exception:
            return pd.DataFrame(), "missing"
    return pd.DataFrame(), "missing"


def load_all_bundle(base_dir: Path | None = None, allow_fx_network: bool = True) -> dict[str, Any]:
    root = base_dir or ROOT_DIR
    cfg_dir = root / "config"
    core_list = load_watchlist(cfg_dir / "tickers.json")
    swing_list = load_watchlist(cfg_dir / "tickers_swing.json")

    meta_path, _ = resolve_data_file("snapshot_meta.json", root)
    run_path, _ = resolve_data_file("last_run_status.json", root)
    ind_path, ind_src = resolve_data_file("indicators_latest.csv", root)
    plan_path, plan_src = resolve_data_file("paper_plan_swing_latest.json", root)
    rule_path, rule_src = resolve_data_file("rule_comparison_latest.json", root)
    filings_path, filings_src = resolve_data_file("filings_latest.csv", root)

    snapshot_meta = load_json_safe(meta_path)
    last_run = load_json_safe(run_path)
    raw_ind = load_csv_safe(ind_path)
    paper_plan = load_json_safe(plan_path)
    rule_comp = load_json_safe(rule_path)
    filings_df = load_csv_safe(filings_path)
    ohlcv_df, bars_src = load_ohlcv_with_fallback(root)
    umbrella_map = load_umbrella_map(root)

    usd_krw, fx_src = get_usd_krw_rate(snapshot_meta, allow_network=allow_fx_network)
    indicators_df = enrich_indicators(raw_ind, core_list, swing_list, paper_plan)
    is_cloud = (bars_src == "cloud") or any(s == "cloud" for s in (ind_src, plan_src, rule_src, filings_src))

    return {
        "core_list": core_list,
        "swing_list": swing_list,
        "core_symbols": [x["symbol"] for x in core_list],
        "swing_symbols": [x["symbol"] for x in swing_list],
        "all_symbols": list(dict.fromkeys([x["symbol"] for x in core_list + swing_list])),
        "role_map": {x["symbol"]: x["role"] for x in core_list + swing_list},
        "snapshot_meta": snapshot_meta,
        "last_run": last_run,
        "indicators_df": indicators_df,
        "paper_plan": paper_plan,
        "rule_comp": rule_comp,
        "filings_df": filings_df,
        "ohlcv_df": ohlcv_df,
        "umbrella_map": umbrella_map,
        "is_cloud": is_cloud,
        "usd_krw": usd_krw,
        "fx_source": fx_src,
    }


def enrich_indicators(
    indicators_df: pd.DataFrame | None,
    core_list: list[dict[str, str]],
    swing_list: list[dict[str, str]],
    paper_plan: dict[str, Any] | None,
) -> pd.DataFrame:
    core_set = {x["symbol"] for x in core_list}
    swing_set = {x["symbol"] for x in swing_list}
    role_map = {x["symbol"]: x["role"] for x in core_list + swing_list}

    dec_map: dict[str, str] = {}
    if paper_plan:
        for row in paper_plan.get("evaluations", []) or []:
            if isinstance(row, dict) and row.get("symbol"):
                code = str(row.get("decision", "")).upper()
                dec_map[str(row["symbol"]).strip().upper()] = DECISION_KO.get(code, "관망")

    if indicators_df is None or indicators_df.empty:
        rows = []
        for x in core_list:
            rows.append({"symbol": x["symbol"], "name_ko": ko_name(x["symbol"]), "group": "장기 코어", "role": x["role"], "판정": dec_map.get(x["symbol"], "코어")})
        for x in swing_list:
            if x["symbol"] not in core_set:
                rows.append({"symbol": x["symbol"], "name_ko": ko_name(x["symbol"]), "group": "스윙 실험", "role": x["role"], "판정": dec_map.get(x["symbol"], "미평가")})
        return pd.DataFrame(rows)

    df = indicators_df.copy()
    if "symbol" in df.columns:
        df["symbol"] = df["symbol"].astype(str).str.strip().str.upper()
    df["name_ko"] = df["symbol"].map(ko_name)
    if "ret_1d_pct" in df.columns and "daily_return_pct" not in df.columns:
        df["daily_return_pct"] = df["ret_1d_pct"]

    df["group"] = df["symbol"].map(
        lambda s: "공통" if (s in core_set and s in swing_set) else ("장기 코어" if s in core_set else ("스윙 실험" if s in swing_set else "기타"))
    )
    df["role"] = df["symbol"].map(lambda s: role_map.get(s, ""))
    df["판정"] = df["symbol"].map(lambda s: dec_map.get(s, "코어" if s in core_set else "미평가"))
    if "history_status" in df.columns:
        df["상태"] = df["history_status"].astype(str).str.strip().str.lower().map(lambda v: HISTORY_KO.get(v, "정상"))
    else:
        df["상태"] = "정상"

    for col in ("close", "daily_return_pct", "vol_20d_ann_pct", "vol_ratio_20d", "drawdown_52w_pct", "bars_count"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def slice_by_lookback(df: pd.DataFrame, window_ko: str) -> pd.DataFrame:
    days = LOOKBACK_DAYS.get(window_ko)
    if df.empty or days is None:
        return df.copy()
    cutoff = df["date"].max() - timedelta(days=days)
    return df[df["date"] >= cutoff].copy()


def build_status_strip(bundle: dict[str, Any]) -> str:
    meta = bundle["snapshot_meta"] or {}
    last_run = bundle["last_run"] or {}
    ohlcv_df = bundle["ohlcv_df"]

    parts: list[str] = []
    as_of = str(meta.get("as_of_date") or "").strip()
    if not as_of and not ohlcv_df.empty and "date" in ohlcv_df.columns:
        max_dt = ohlcv_df["date"].max()
        if pd.notna(max_dt):
            as_of = max_dt.strftime("%Y-%m-%d")
    if as_of:
        parts.append(f"기준일 {as_of}")

    updated = str(meta.get("generated_at_kst") or "").strip()
    if not updated and last_run.get("finished_at_utc"):
        raw = str(last_run["finished_at_utc"]).strip().replace("Z", "+00:00")
        try:
            dt_utc = datetime.fromisoformat(raw)
            if dt_utc.tzinfo is None:
                dt_utc = dt_utc.replace(tzinfo=timezone.utc)
            updated = dt_utc.astimezone(KST).strftime("%Y-%m-%d %H:%M KST")
        except ValueError:
            updated = ""
    if updated:
        parts.append(f"갱신 {updated}")

    usd_krw = bundle.get("usd_krw")
    if usd_krw:
        parts.append(f"1달러 = {usd_krw:,.0f}원")

    parts.append(STATUS_KO.get(str(last_run.get("overall_status") or "OK").upper(), "정상"))

    src_raw = str(meta.get("source") or "").strip().lower()
    if bundle["is_cloud"]:
        parts.append("자동 수집" if src_raw == "github-actions" else ("로컬 수집" if src_raw == "local-windows" else "웹 조회"))
    else:
        parts.append("로컬 조회")

    return " · ".join(parts)


def get_core_top5_drawdown(indicators_df: pd.DataFrame, core_symbols: list[str]) -> pd.DataFrame:
    if indicators_df.empty or "drawdown_52w_pct" not in indicators_df.columns:
        return pd.DataFrame()
    sub = indicators_df[indicators_df["symbol"].isin(core_symbols) & indicators_df["drawdown_52w_pct"].notna()].copy()
    if sub.empty:
        return pd.DataFrame()
    return sub.sort_values("drawdown_52w_pct", ascending=True).head(5).reset_index(drop=True)


# ---------------------------------------------------------------------------
# 브리핑 & 벤토 HTML 빌더 (모두 단일 라인 — 마크다운 코드블록 방지)
# ---------------------------------------------------------------------------
def build_smart_brief_lines(bundle: dict[str, Any]) -> list[str]:
    """실제 데이터에서 핵심 3줄 한국어 요약을 생성합니다 (한국어명 전용, 호버 시 영문 티커)."""
    lines: list[str] = []
    ind_df = bundle["indicators_df"]

    # 01. 장기 코어 낙폭 상위 3종목
    top3 = get_core_top5_drawdown(ind_df, bundle["core_symbols"]).head(3)
    if not top3.empty:
        top3_txt = ", ".join(
            f'{ko_span(r["symbol"], bold=True)} <b>({float(r["drawdown_52w_pct"]):.1f}%)</b>'
            for _, r in top3.iterrows()
        )
        lines.append(f"장기 코어 낙폭 상위는 {top3_txt}입니다.")
    else:
        lines.append("장기 코어 낙폭 지표를 준비 중입니다.")

    # 02. 스윙 점검 결과
    plan = bundle["paper_plan"]
    if plan and plan.get("evaluations"):
        buy_syms: list[str] = []
        cap_syms: list[str] = []
        for row in plan.get("evaluations", []) or []:
            if not isinstance(row, dict):
                continue
            code = str(row.get("decision", "")).upper()
            sym = str(row.get("symbol", "")).strip().upper()
            if code == "PLAN_BUY" and sym:
                buy_syms.append(sym)
            elif code == "CAPPED" and sym:
                cap_syms.append(sym)
        if buy_syms or cap_syms:
            parts = []
            if buy_syms:
                parts.append(f'<b>매수 검토 {len(buy_syms)}건</b>({", ".join(ko_span(s) for s in buy_syms)})')
            if cap_syms:
                parts.append(f'<b>한도 보류 {len(cap_syms)}건</b>({", ".join(ko_span(s) for s in cap_syms)})')
            lines.append(f'스윙 점검 결과 {", ".join(parts)}이 포착됐습니다.')
        else:
            lines.append("스윙 점검 결과 현재 매수 검토·한도 보류 종목이 없습니다.")
    else:
        lines.append("스윙 점검 자료를 준비 중입니다.")

    # 03. 최근 주요 공시 & 상장 단기 종목 안내
    short_syms = sorted(ind_df.loc[ind_df["상태"] == "상장 단기", "symbol"].dropna().astype(str).unique().tolist()) if (not ind_df.empty and "상태" in ind_df.columns and "symbol" in ind_df.columns) else []
    short_note = f'상장 단기 종목({", ".join(ko_span(s) for s in short_syms)})은 낙폭 계산에서 제외됩니다.' if short_syms else ""

    filing_part = ""
    fdf_raw = bundle["filings_df"]
    umb_map = bundle["umbrella_map"]
    if fdf_raw is not None and not fdf_raw.empty:
        fdf = fdf_raw.copy()
        fdf["symbol"] = fdf["symbol"].astype(str).str.strip().str.upper() if "symbol" in fdf.columns else ""
        fdf["entity_type"] = fdf["entity_type"].astype(str).str.strip().str.lower() if "entity_type" in fdf.columns else ""
        is_umb = fdf.apply(lambda r: umb_map[r["symbol"]] if r["symbol"] in umb_map else (r["entity_type"] in {"etf", "umbrella_trust"}), axis=1)
        op = fdf[~is_umb].copy()
        if not op.empty:
            if "filing_date" in op.columns:
                op = op.sort_values(["filing_date", "symbol"], ascending=[False, True], na_position="last")
            latest = op.iloc[0]
            l_sym = str(latest.get("symbol", "")).strip().upper()
            l_form = html.escape(str(latest.get("form", "")))
            l_date = html.escape(str(latest.get("filing_date", "")))
            filing_part = f'최근 주요 공시는 {ko_span(l_sym, bold=True)} ({l_form}, {l_date}) 등 총 {len(op)}건'

    if filing_part and short_note:
        lines.append(f"{filing_part}이며, {short_note}")
    elif filing_part:
        lines.append(f"{filing_part}입니다.")
    elif short_note:
        lines.append(short_note)
    else:
        lines.append("전체 종목 시세 및 지표가 정상적으로 반영되었습니다.")

    return lines[:3]


def build_brief_card_html(bundle: dict[str, Any]) -> str:
    lines = build_smart_brief_lines(bundle)
    rows = "".join(
        f'<div class="sr-brief-row"><span class="sr-num-dot">{idx:02d}</span><span>{line}</span></div>'
        for idx, line in enumerate(lines, 1)
    )
    return f'<div class="sr-bento"><div class="sr-bento-title"><span>오늘의 브리핑 요약</span><span class="sr-bento-sub">종목명 위에 마우스를 올리면 티커가 표시됩니다</span></div>{rows}</div>'


def build_swing_bento_html(bundle: dict[str, Any], currency: str) -> str:
    """홈 우측 40% 벤토: 스윙 매수 검토 (+ 한도 보류)."""
    plan = bundle["paper_plan"]
    usd_krw = bundle.get("usd_krw")
    if not plan or not plan.get("evaluations"):
        return '<div class="sr-bento"><div class="sr-bento-title"><span>스윙 매수 검토</span></div><div class="sr-muted">스윙 점검 자료가 없습니다.</div></div>'

    picked: list[tuple[dict[str, Any], str]] = []
    for row in plan.get("evaluations", []) or []:
        if not isinstance(row, dict):
            continue
        code = str(row.get("decision", "")).upper()
        if code in {"PLAN_BUY", "CAPPED"}:
            picked.append((row, DECISION_KO[code]))

    if not picked:
        return '<div class="sr-bento"><div class="sr-bento-title"><span>스윙 매수 검토</span></div><div class="sr-muted">현재 매수 검토·한도 보류 종목이 없습니다.</div></div>'

    rows_html = []
    for row, label in picked:
        sym = str(row.get("symbol", "")).strip().upper()
        price_txt = format_price(row.get("close"), currency, usd_krw)
        dd = row.get("drawdown_52w_pct")
        dd_txt = f"{float(dd):.1f}%" if dd is not None and pd.notna(dd) else "-"
        fg = DECISION_COLORS[label]
        bg = DECISION_BG[label]
        rows_html.append(
            f'<div class="sr-swing-row">'
            f'<div><div class="sr-swing-name">{ko_span(sym)}</div>'
            f'<div class="sr-swing-sub">{html.escape(price_txt)} · 52주 {dd_txt}</div></div>'
            f'<span class="sr-pill" style="color:{fg};background:{bg};">{label}</span>'
            f'</div>'
        )
    return (
        f'<div class="sr-bento">'
        f'<div class="sr-bento-title"><span>스윙 매수 검토</span><span class="sr-bento-sub">{len(picked)}건</span></div>'
        f'{"".join(rows_html)}'
        f'</div>'
    )


def _build_group_mini_card(title: str, ind_df: pd.DataFrame, symbols: list[str], currency: str, usd_krw: float | None) -> str:
    sub = ind_df[ind_df["symbol"].isin(symbols)].copy() if (not ind_df.empty and "symbol" in ind_df.columns) else pd.DataFrame()
    short_syms = sorted(sub.loc[sub["상태"] == "상장 단기", "symbol"].dropna().astype(str).unique().tolist()) if (not sub.empty and "상태" in sub.columns) else []

    dd_html = '<div class="sr-muted">자료 없음</div>'
    if not sub.empty and "drawdown_52w_pct" in sub.columns:
        dd_top = sub[sub["drawdown_52w_pct"].notna()].sort_values("drawdown_52w_pct", ascending=True).head(5)
        if not dd_top.empty:
            dd_rows = []
            for _, r in dd_top.iterrows():
                p_txt = format_price(r.get("close"), currency, usd_krw)
                dd_txt = f"{float(r['drawdown_52w_pct']):.1f}%"
                dd_rows.append(f'<div class="sr-mini-row"><span>{ko_span(r["symbol"], bold=True)} · {html.escape(p_txt)}</span><span>{dd_txt}</span></div>')
            dd_html = "".join(dd_rows)
    short_note = f'<div class="sr-muted" style="margin-top:4px;font-size:0.74rem;">상장 단기 종목({", ".join(ko_span(s) for s in short_syms)}) 제외</div>' if short_syms else ""

    vol_html = '<div class="sr-muted">자료 없음</div>'
    if not sub.empty and "vol_20d_ann_pct" in sub.columns:
        vol_top = sub[sub["vol_20d_ann_pct"].notna()].sort_values("vol_20d_ann_pct", ascending=False).head(5)
        if not vol_top.empty:
            vol_html = "".join(
                f'<div class="sr-mini-row"><span>{ko_span(r["symbol"], bold=True)}</span><span>{float(r["vol_20d_ann_pct"]):.1f}%</span></div>'
                for _, r in vol_top.iterrows()
            )
    return (
        f'<div class="sr-mini-card">'
        f'<div class="sr-mini-title">{html.escape(title)}</div>'
        f'<div class="sr-mini-sub">52주 낙폭 상위 5</div>{dd_html}{short_note}'
        f'<div class="sr-mini-sub">20일 변동성 상위 5</div>{vol_html}'
        f'</div>'
    )


def build_structured_brief_html(bundle: dict[str, Any], currency: str) -> dict[str, str]:
    ind_df = bundle["indicators_df"]
    usd_krw = bundle.get("usd_krw")
    core_card = _build_group_mini_card(f"장기 코어 ({len(bundle['core_symbols'])}종목)", ind_df, bundle["core_symbols"], currency, usd_krw)
    swing_card = _build_group_mini_card(f"스윙 실험 ({len(bundle['swing_symbols'])}종목)", ind_df, bundle["swing_symbols"], currency, usd_krw)
    groups_html = f'<div class="sr-mini-grid">{core_card}{swing_card}</div>'

    buckets: dict[str, list[str]] = {"매수 검토": [], "한도 보류": [], "제외": []}
    plan = bundle["paper_plan"]
    if plan and plan.get("evaluations"):
        for row in plan.get("evaluations", []) or []:
            if not isinstance(row, dict):
                continue
            ko = DECISION_KO.get(str(row.get("decision", "")).upper())
            if ko in buckets and row.get("symbol"):
                buckets[ko].append(ko_span(row["symbol"]))
    pill_items = []
    for k in ("매수 검토", "한도 보류", "제외"):
        joined = ", ".join(buckets[k])
        suffix = f" ({joined})" if joined else ""
        pill_items.append(f'<span class="sr-pill" style="color:{DECISION_COLORS[k]};background:{DECISION_BG[k]};">{k} {len(buckets[k])}건{suffix}</span>')
    swing_badges_html = f'<div class="sr-mini-sub">스윙 판정 요약</div><div style="display:flex;flex-wrap:wrap;gap:8px;margin:4px 0 10px 0;">{"".join(pill_items)}</div>'

    filing_body = '<div class="sr-muted">최근 공시 없음</div>'
    fdf_raw = bundle["filings_df"]
    umb_map = bundle["umbrella_map"]
    if fdf_raw is not None and not fdf_raw.empty:
        fdf = fdf_raw.copy()
        fdf["symbol"] = fdf["symbol"].astype(str).str.strip().str.upper() if "symbol" in fdf.columns else ""
        fdf["entity_type"] = fdf["entity_type"].astype(str).str.strip().str.lower() if "entity_type" in fdf.columns else ""
        is_umb = fdf.apply(lambda r: umb_map[r["symbol"]] if r["symbol"] in umb_map else (r["entity_type"] in {"etf", "umbrella_trust"}), axis=1)
        op = fdf[~is_umb].copy()
        if not op.empty:
            if "filing_date" in op.columns:
                op = op.sort_values(["filing_date", "symbol"], ascending=[False, True], na_position="last")
            rows = []
            for _, r in op.head(5).iterrows():
                form = html.escape(str(r.get("form", "")))
                fdate = html.escape(str(r.get("filing_date", "")))
                kind = html.escape(ENTITY_KO.get(str(r.get("entity_type", "")), "기업"))
                url = str(r.get("sec_url", "") or "").strip()
                link = f'<a class="sr-brief-link" href="{html.escape(url)}" target="_blank" rel="noopener">열기</a>' if url.startswith("http") else ""
                rows.append(f'<div class="sr-mini-row"><span>{ko_span(r["symbol"], bold=True)} · {form} <span style="color:{TEXT_MUTED};font-size:0.76rem;">({kind}, {fdate})</span></span>{link}</div>')
            filing_body = "".join(rows)
    filings_html = f'<div class="sr-mini-sub">최근 주요 공시</div><div class="sr-mini-card" style="margin-top:4px;">{filing_body}</div>'
    return {"groups_html": groups_html, "swing_badges_html": swing_badges_html, "filings_html": filings_html}


# ---------------------------------------------------------------------------
# Plotly 차트 빌더 (Warm Ivory & Espresso 톤 통일)
# ---------------------------------------------------------------------------
def _apply_layout(fig: go.Figure, title: str = "", height: int = 440, margin: dict[str, int] | None = None, transparent: bool = False) -> go.Figure:
    bg = "rgba(0,0,0,0)" if transparent else BG_CARD
    fig.update_layout(
        template="plotly_white",
        title=dict(text=title, font=dict(size=14, color=INK_CHARCOAL), x=0.01, xanchor="left") if title else None,
        paper_bgcolor=bg,
        plot_bgcolor=bg,
        font=dict(color=INK_CHARCOAL, size=12),
        height=height,
        margin=margin or dict(l=54, r=28, t=48, b=42),
        hoverlabel=dict(bgcolor=INK_CHARCOAL, font_color="#FFFDF9", font_size=12, bordercolor=INK_CHARCOAL),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0, font=dict(size=11, color=TEXT_MUTED)),
    )
    return fig


def build_core_top5_bar(top5_df: pd.DataFrame, currency: str, usd_krw: float | None) -> go.Figure:
    """홈 좌측 60% 벤토: 장기 코어 낙폭 TOP 5 (한국어명 전용, 티커는 호버)."""
    if top5_df.empty:
        return _apply_layout(go.Figure(), title="장기 코어 낙폭 자료 없음", height=290, transparent=True)
    plot_df = top5_df.sort_values("drawdown_52w_pct", ascending=False).copy()
    labels = [ko_name(row["symbol"]) for _, row in plot_df.iterrows()]
    vals = plot_df["drawdown_52w_pct"].tolist()
    custom = [
        (str(row["symbol"]), format_price(row.get("close"), currency, usd_krw))
        for _, row in plot_df.iterrows()
    ]
    # 가장 깊은 낙폭 막대만 숲색 강조, 나머지는 차콜
    colors = [INK_CHARCOAL] * len(vals)
    if vals:
        deepest_idx = int(pd.Series(vals).idxmin())
        colors[deepest_idx] = FOREST_GREEN

    fig = go.Figure(
        data=go.Bar(
            x=vals,
            y=labels,
            orientation="h",
            marker=dict(color=colors, line=dict(width=0)),
            text=[f"{v:.1f}%" for v in vals],
            textposition="outside",
            textfont=dict(color=INK_CHARCOAL, size=12),
            customdata=custom,
            hovertemplate="<b>%{y}</b> (%{customdata[0]})<br>현재가: %{customdata[1]}<br>52주 낙폭: %{x:.2f}%<extra></extra>",
        )
    )
    min_val = min(vals) if vals else -10.0
    fig.update_xaxes(range=[min_val * 1.25, 0], ticksuffix="%", showgrid=True, gridcolor="#ECE6DA", zeroline=True, zerolinecolor=BORDER_HAIRLINE)
    fig.update_yaxes(showgrid=False)
    return _apply_layout(fig, height=295, margin=dict(l=118, r=42, t=10, b=28), transparent=True)


def build_risk_drawdown_scatter(indicators_df: pd.DataFrame, currency: str, usd_krw: float | None, color_by: str = "group") -> tuple[go.Figure, list[str]]:
    if indicators_df.empty or not {"symbol", "vol_20d_ann_pct", "drawdown_52w_pct"}.issubset(indicators_df.columns):
        return _apply_layout(go.Figure(), title="위험·낙폭 분포 (자료 없음)", height=460), []
    df = indicators_df.copy()
    valid = df["vol_20d_ann_pct"].notna() & df["drawdown_52w_pct"].notna()
    excluded = sorted(df.loc[~valid, "symbol"].dropna().astype(str).unique().tolist())
    plot_df = df.loc[valid].copy()
    if plot_df.empty:
        return _apply_layout(go.Figure(), title="위험·낙폭 분포 (표시 가능 종목 없음)", height=460), excluded

    fig = go.Figure()
    if color_by == "판정":
        cat_col = "판정"
        color_map = {**DECISION_COLORS, "코어": INK_CHARCOAL, "미평가": "#9A9488"}
        cat_order = ["매수 검토", "한도 보류", "제외", "관망", "코어", "미평가"]
    else:
        cat_col = "group"
        color_map = GROUP_COLORS
        cat_order = ["장기 코어", "스윙 실험", "공통", "기타"]

    cats = [c for c in cat_order if c in set(plot_df[cat_col].astype(str))]
    for c in sorted(set(plot_df[cat_col].astype(str))):
        if c not in cats:
            cats.append(c)

    for cat in cats:
        sub = plot_df[plot_df[cat_col].astype(str) == cat]
        custom = [
            (ko_name(r["symbol"]), str(r["symbol"]), str(r["group"]), str(r["판정"]), format_price(r.get("close"), currency, usd_krw))
            for _, r in sub.iterrows()
        ]
        fig.add_trace(
            go.Scatter(
                x=sub["vol_20d_ann_pct"],
                y=sub["drawdown_52w_pct"],
                mode="markers+text",
                name=cat,
                text=[ko_name(s) for s in sub["symbol"]],
                textposition="top center",
                textfont=dict(size=10, color=INK_CHARCOAL),
                marker=dict(size=12, color=color_map.get(cat, SLATE_LINE), line=dict(color=BG_CARD, width=1.4), opacity=0.92),
                customdata=custom,
                hovertemplate="<b>%{customdata[0]}</b> (%{customdata[1]})<br>구분: %{customdata[2]} · %{customdata[3]}<br>현재가: %{customdata[4]}<br>20일 변동성: %{x:.2f}%<br>52주 낙폭: %{y:.2f}%<extra></extra>",
            )
        )
    fig.add_hline(y=-15.0, line_dash="dot", line_color=BRONZE_AMBER, line_width=1.1)
    fig.add_annotation(xref="paper", x=0.99, y=-15.0, yshift=9, xanchor="right", showarrow=False, text="스윙 기본 기준선 (-15%)", font=dict(size=10, color=BRONZE_AMBER))
    fig.update_xaxes(title_text="20일 변동성 (연환산 %)", ticksuffix="%", showgrid=True, gridcolor="#ECE6DA", zeroline=False)
    fig.update_yaxes(title_text="52주 낙폭 (%)", ticksuffix="%", showgrid=True, gridcolor="#ECE6DA", zeroline=True, zerolinecolor=BORDER_HAIRLINE)
    return _apply_layout(fig, title="위험·낙폭 분포 (20일 변동성 vs 52주 낙폭)", height=500), excluded


def build_candlestick_figure(ohlcv_df: pd.DataFrame, symbol: str, window_ko: str, currency: str, usd_krw: float | None) -> go.Figure:
    df = ohlcv_df[ohlcv_df["symbol"] == symbol].copy().sort_values("date")
    if df.empty:
        return _apply_layout(go.Figure(), title=f"{ko_name(symbol)} 시세 자료 없음", height=460)
    mult = float(usd_krw) if (currency == "KRW" and usd_krw and usd_krw > 0) else 1.0
    for c in ("open", "high", "low", "close"):
        df[c] = df[c] * mult
    df["sma20"] = df["close"].rolling(20, min_periods=20).mean()
    df["sma50"] = df["close"].rolling(50, min_periods=50).mean()
    df = slice_by_lookback(df, window_ko)

    price_fmt = ",.0f" if currency == "KRW" and mult > 1.0 else ",.2f"
    prefix = "" if (currency == "KRW" and mult > 1.0) else "$"
    suffix = "원" if (currency == "KRW" and mult > 1.0) else ""

    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.05, row_heights=[0.74, 0.26])
    fig.add_trace(go.Candlestick(x=df["date"], open=df["open"], high=df["high"], low=df["low"], close=df["close"], name=ko_name(symbol), increasing_line_color=FOREST_GREEN, decreasing_line_color=CLAY_DOWN, increasing_fillcolor=FOREST_GREEN, decreasing_fillcolor=CLAY_DOWN), row=1, col=1)
    if df["sma20"].notna().any():
        fig.add_trace(go.Scatter(x=df["date"], y=df["sma20"], mode="lines", name="20일 이평", line=dict(color=BRONZE_AMBER, width=1.6), hovertemplate=f"20일 이평: {prefix}%{{y:{price_fmt}}}{suffix}<extra></extra>"), row=1, col=1)
    if df["sma50"].notna().any():
        fig.add_trace(go.Scatter(x=df["date"], y=df["sma50"], mode="lines", name="50일 이평", line=dict(color=INK_CHARCOAL, width=1.5), hovertemplate=f"50일 이평: {prefix}%{{y:{price_fmt}}}{suffix}<extra></extra>"), row=1, col=1)
    vol_colors = ["rgba(44,110,73,0.40)" if c >= o else "rgba(156,74,63,0.40)" for o, c in zip(df["open"].fillna(df["close"]), df["close"])]
    fig.add_trace(go.Bar(x=df["date"], y=df["volume"].fillna(0), name="거래량", marker_color=vol_colors, hovertemplate="거래량: %{y:,.0f}<extra></extra>"), row=2, col=1)
    fig.update_xaxes(rangeslider_visible=False, showgrid=True, gridcolor="#ECE6DA", row=1, col=1)
    fig.update_xaxes(showgrid=True, gridcolor="#ECE6DA", row=2, col=1)
    fig.update_yaxes(title_text=f"가격 ({'원' if suffix else 'USD'})", tickprefix=prefix, ticksuffix=suffix, showgrid=True, gridcolor="#ECE6DA", row=1, col=1)
    fig.update_yaxes(title_text="거래량", showgrid=True, gridcolor="#ECE6DA", row=2, col=1)
    _apply_layout(fig, title=f"{ko_name(symbol)} ({symbol}) · 캔들·이동평균 ({window_ko})", height=520)
    fig.update_layout(hovermode="x unified")
    return fig


def build_correlation_heatmap(ohlcv_df: pd.DataFrame, symbols: list[str], group_label: str) -> tuple[go.Figure, int]:
    sub = ohlcv_df[ohlcv_df["symbol"].isin(symbols)].copy()
    if sub.empty:
        return _apply_layout(go.Figure(), title="상관관계 히트맵 (자료 없음)", height=460), 0
    pivot = sub.pivot_table(index="date", columns="symbol", values="close", aggfunc="last").sort_index()
    rets = pivot.pct_change(fill_method=None)
    keep = [c for c in rets.columns if rets[c].notna().sum() >= 5]
    rets = rets[keep]
    if rets.shape[1] < 2:
        return _apply_layout(go.Figure(), title="비교 가능한 종목이 부족합니다", height=460), int(rets.shape[1])
    corr = rets.corr().round(2)
    ordered = [s for s in symbols if s in corr.columns] + [s for s in corr.columns if s not in symbols]
    corr = corr.loc[ordered, ordered]
    labels = [ko_name(s) for s in ordered]
    n = len(ordered)
    hm_kw: dict[str, Any] = dict(
        z=corr.values, x=labels, y=labels, zmin=-1.0, zmax=1.0, zmid=0.0,
        colorscale=[[0.0, "#355C4B"], [0.5, "#FFFDF9"], [1.0, "#9C4A3F"]],
        colorbar=dict(title="상관계수", thickness=14, len=0.88),
        hovertemplate="%{y} vs %{x}<br>상관계수: %{z:.2f}<extra></extra>",
    )
    if n <= 14:
        hm_kw["text"] = corr.values
        hm_kw["texttemplate"] = "%{text:.2f}"
        hm_kw["textfont"] = dict(size=10, color=INK_CHARCOAL)
    fig = go.Figure(data=go.Heatmap(**hm_kw))
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(tickangle=-35)
    return _apply_layout(fig, title=f"일간 수익률 상관관계 — {group_label} ({n}종목)", height=max(480, min(680, 26 * n + 150)), margin=dict(l=98, r=32, t=54, b=82)), n


def build_normalized_performance(ohlcv_df: pd.DataFrame, symbols: list[str], window_ko: str = "6개월") -> go.Figure:
    if not symbols or ohlcv_df.empty:
        return _apply_layout(go.Figure(), title="상대성과 비교 (종목을 선택하세요)", height=460)
    sub = slice_by_lookback(ohlcv_df[ohlcv_df["symbol"].isin(symbols)].copy(), window_ko)
    fig = go.Figure()
    for i, sym in enumerate(symbols):
        s_df = sub[sub["symbol"] == sym].sort_values("date")
        if s_df.empty or float(s_df["close"].iloc[0]) <= 0:
            continue
        fig.add_trace(
            go.Scatter(
                x=s_df["date"],
                y=(s_df["close"] / float(s_df["close"].iloc[0])) * 100.0,
                mode="lines",
                name=ko_name(sym),
                line=dict(color=SERIES_PALETTE[i % len(SERIES_PALETTE)], width=2.1),
                hovertemplate=f"<b>{ko_name(sym)}</b> ({sym}): %{{y:.2f}} (기준=100)<extra></extra>",
            )
        )
    fig.add_hline(y=100.0, line_dash="dot", line_color=BRONZE_AMBER, line_width=1)
    fig.update_xaxes(showgrid=True, gridcolor="#ECE6DA")
    fig.update_yaxes(title_text="지수 (기준=100)", showgrid=True, gridcolor="#ECE6DA")
    _apply_layout(fig, title=f"상대성과 비교 (시작일 기준 = 100, {window_ko})", height=480)
    fig.update_layout(hovermode="x unified")
    return fig


def build_underwater_drawdown(ohlcv_df: pd.DataFrame, symbols: list[str], window_ko: str = "전체") -> go.Figure:
    if not symbols or ohlcv_df.empty:
        return _apply_layout(go.Figure(), title="낙폭 추이 (종목을 선택하세요)", height=440)
    sub = ohlcv_df[ohlcv_df["symbol"].isin(symbols)].copy()
    fig = go.Figure()
    is_single = len(symbols) == 1
    for i, sym in enumerate(symbols):
        s_df = sub[sub["symbol"] == sym].sort_values("date").copy()
        if s_df.empty:
            continue
        s_df["dd_pct"] = ((s_df["close"] / s_df["close"].cummax()) - 1.0) * 100.0
        s_df = slice_by_lookback(s_df, window_ko)
        if s_df.empty:
            continue
        color = CLAY_DOWN if is_single else SERIES_PALETTE[i % len(SERIES_PALETTE)]
        kw: dict[str, Any] = dict(x=s_df["date"], y=s_df["dd_pct"], mode="lines", name=ko_name(sym), line=dict(color=color, width=1.9), hovertemplate=f"<b>{ko_name(sym)}</b> ({sym}) 낙폭: %{{y:.2f}}%<extra></extra>")
        if is_single:
            kw["fill"] = "tozeroy"
            kw["fillcolor"] = "rgba(156,74,63,0.14)"
        elif i == 0:
            kw["fill"] = "tozeroy"
            kw["fillcolor"] = "rgba(44,110,73,0.08)"
        fig.add_trace(go.Scatter(**kw))
    fig.add_hline(y=0.0, line_color=BORDER_HAIRLINE, line_width=1)
    fig.update_xaxes(showgrid=True, gridcolor="#ECE6DA")
    fig.update_yaxes(title_text="고점 대비 낙폭 (%)", ticksuffix="%", showgrid=True, gridcolor="#ECE6DA")
    _apply_layout(fig, title=f"낙폭 추이 ({window_ko})", height=460)
    fig.update_layout(hovermode="x unified")
    return fig


# ---------------------------------------------------------------------------
# 탭 렌더링
# ---------------------------------------------------------------------------
def render_home_tab(bundle: dict[str, Any], currency: str) -> None:
    """Bento 1스크린 홈: 상단 브리핑 카드 + 하단 60:40 분할(낙폭 TOP 5 / 스윙 매수 검토)."""
    st.markdown(build_brief_card_html(bundle), unsafe_allow_html=True)

    with st.expander("전체 브리핑 펼치기"):
        blocks = build_structured_brief_html(bundle, currency)
        st.markdown(blocks["groups_html"], unsafe_allow_html=True)
        st.markdown(blocks["swing_badges_html"], unsafe_allow_html=True)
        rule_comp = bundle["rule_comp"]
        if rule_comp and rule_comp.get("presets"):
            p_rows = [
                {
                    "유형": PRESET_KO.get(str(p.get("preset", "")), str(p.get("label_ko") or "")),
                    "낙폭 기준": p.get("max_drawdown_52w_pct"),
                    "일일 상한": p.get("max_orders_per_day"),
                    "매수 검토": p.get("plan_buy_count"),
                    "한도 보류": p.get("capped_count"),
                    "제외": p.get("blocked_count"),
                    "검토 종목": ", ".join(ko_name(s) for s in (p.get("plan_buy_symbols") or [])) or "-",
                }
                for p in (rule_comp.get("presets") or [])
                if isinstance(p, dict)
            ]
            if p_rows:
                st.markdown('<div class="sr-mini-sub">규칙 비교표</div>', unsafe_allow_html=True)
                st.dataframe(pd.DataFrame(p_rows), width="stretch", hide_index=True, column_config={"낙폭 기준": st.column_config.NumberColumn(format="%.1f%%")})
        st.markdown(blocks["filings_html"], unsafe_allow_html=True)

    left_col, right_col = st.columns([6, 4], gap="medium")
    with left_col:
        with st.container(border=True):
            st.markdown('<div class="sr-bento-title" style="margin-bottom:4px;"><span>장기 코어 낙폭 TOP 5</span><span class="sr-bento-sub">52주 고점 대비</span></div>', unsafe_allow_html=True)
            top5 = get_core_top5_drawdown(bundle["indicators_df"], bundle["core_symbols"])
            if top5.empty:
                st.info("표시할 장기 코어 낙폭 자료가 없습니다.")
            else:
                st.plotly_chart(build_core_top5_bar(top5, currency, bundle.get("usd_krw")), width="stretch")

    with right_col:
        st.markdown(build_swing_bento_html(bundle, currency), unsafe_allow_html=True)


def render_swing_tab(bundle: dict[str, Any], currency: str) -> None:
    usd_krw = bundle.get("usd_krw")
    price_col_label = "현재가 (원)" if (currency == "KRW" and usd_krw) else "현재가 ($)"
    price_fmt = st.column_config.NumberColumn(format="%,.0f원") if (currency == "KRW" and usd_krw) else st.column_config.NumberColumn(format="$%.2f")

    plan = bundle["paper_plan"]
    if not plan:
        st.info("스윙 점검 자료가 아직 없습니다.")
    else:
        counts_ko = {"매수 검토": 0, "한도 보류": 0, "관망": 0, "제외": 0}
        rows_ko = []
        for row in plan.get("evaluations", []) or []:
            if not isinstance(row, dict):
                continue
            sym = str(row.get("symbol", "")).strip().upper()
            label = DECISION_KO.get(str(row.get("decision", "")).upper(), "관망")
            counts_ko[label] = counts_ko.get(label, 0) + 1
            reason_clean = str(row.get("reason") or "").replace("short_history", "상장 단기").replace("drawdown_52w_pct", "52주 낙폭").replace("PLAN_BUY", "매수 검토")
            rows_ko.append({
                "종목명": ko_name(sym),
                "티커": sym,
                "판정": label,
                price_col_label: convert_price(row.get("close"), currency, usd_krw),
                "52주 낙폭": row.get("drawdown_52w_pct"),
                "사유": reason_clean,
            })

        cards_html = "".join(
            f'<div class="sr-stat-card" style="border-top:3px solid {DECISION_COLORS[k]};">'
            f'<div class="sr-stat-label">{k}</div>'
            f'<div class="sr-stat-val" style="color:{DECISION_COLORS[k]};">{counts_ko[k]}건</div>'
            f'</div>'
            for k in ("매수 검토", "한도 보류", "관망", "제외")
        )
        st.markdown(f'<div class="sr-badge-grid">{cards_html}</div>', unsafe_allow_html=True)

        if rows_ko:
            st.markdown('<div class="sr-section-title">스윙 종목별 점검 결과</div>', unsafe_allow_html=True)
            st.dataframe(pd.DataFrame(rows_ko), width="stretch", hide_index=True, column_config={price_col_label: price_fmt, "52주 낙폭": st.column_config.NumberColumn(format="%.2f%%")})

    rule_comp = bundle["rule_comp"]
    if rule_comp:
        st.markdown('<div class="sr-section-title">전략 규칙 비교 (보수형 / 기본형 / 적극형)</div>', unsafe_allow_html=True)
        presets = rule_comp.get("presets", []) or []
        if presets:
            p_rows = [
                {
                    "유형": PRESET_KO.get(str(p.get("preset", "")), str(p.get("label_ko") or "")),
                    "낙폭 기준": p.get("max_drawdown_52w_pct"),
                    "일일 상한": p.get("max_orders_per_day"),
                    "매수 검토": p.get("plan_buy_count"),
                    "한도 보류": p.get("capped_count"),
                    "관망": p.get("skip_count"),
                    "검토 종목": ", ".join(ko_name(s) for s in (p.get("plan_buy_symbols") or [])) or "-",
                }
                for p in presets if isinstance(p, dict)
            ]
            st.dataframe(pd.DataFrame(p_rows), width="stretch", hide_index=True, column_config={"낙폭 기준": st.column_config.NumberColumn(format="%.1f%%")})

        matrix = rule_comp.get("symbol_matrix", []) or []
        if matrix:
            m_rows = [
                {
                    "종목명": ko_name(str(r.get("symbol", ""))),
                    price_col_label: convert_price(r.get("close"), currency, usd_krw),
                    "52주 낙폭": r.get("drawdown_52w_pct"),
                    "상태": HISTORY_KO.get(str(r.get("history_status", "")).lower(), "정상"),
                    "보수형": DECISION_KO.get(str(r.get("conservative_decision", "")).upper(), "관망"),
                    "기본형": DECISION_KO.get(str(r.get("baseline_decision", "")).upper(), "관망"),
                    "적극형": DECISION_KO.get(str(r.get("active_decision", "")).upper(), "관망"),
                }
                for r in matrix if isinstance(r, dict)
            ]
            st.dataframe(pd.DataFrame(m_rows), width="stretch", hide_index=True, column_config={price_col_label: price_fmt, "52주 낙폭": st.column_config.NumberColumn(format="%.2f%%")})


def render_charts_tab(bundle: dict[str, Any], currency: str) -> None:
    chart_mode = st.selectbox(
        "차트 선택",
        options=["위험·낙폭 분포", "캔들·이동평균", "상관관계 히트맵", "상대성과 비교", "낙폭 추이"],
        index=0,
        key="v32_chart_mode",
    )
    ohlcv_df = bundle["ohlcv_df"]
    ind_df = bundle["indicators_df"]
    all_syms = bundle["all_symbols"]
    usd_krw = bundle.get("usd_krw")

    if chart_mode == "위험·낙폭 분포":
        color_choice = st.radio("색상 기준", ["그룹별 (코어 / 스윙)", "스윙 판정별"], horizontal=True, key="v32_sc_color")
        fig, excluded = build_risk_drawdown_scatter(ind_df, currency, usd_krw, color_by="판정" if color_choice.startswith("스윙") else "group")
        st.plotly_chart(fig, width="stretch")
        if excluded:
            st.caption(f"상장 기간이 짧은 종목({', '.join(ko_name(s) for s in excluded)})은 52주 낙폭 계산에서 제외됩니다.")

    elif chart_mode == "캔들·이동평균":
        if ohlcv_df.empty:
            st.info("일봉 시세 자료가 없습니다.")
            return
        avail = sorted(set(ohlcv_df["symbol"].unique()))
        ordered = [s for s in all_syms if s in avail] + [s for s in avail if s not in all_syms]
        c1, c2 = st.columns([3, 2])
        with c1:
            sym = st.selectbox("종목", ordered, format_func=ko_name, key="v32_candle_sym")
        with c2:
            win = st.select_slider("기간", ["1개월", "3개월", "6개월", "1년", "전체"], value="6개월", key="v32_candle_win")
        st.plotly_chart(build_candlestick_figure(ohlcv_df, sym, win, currency, usd_krw), width="stretch")

    elif chart_mode == "상관관계 히트맵":
        if ohlcv_df.empty:
            st.info("일봉 시세 자료가 없습니다.")
            return
        grp = st.radio("대상 그룹", ["전체 (24)", "장기 코어 (11)", "스윙 실험 (13)"], horizontal=True, key="v32_hm_grp")
        syms, label = (bundle["core_symbols"], "장기 코어") if grp.startswith("장기 코어") else ((bundle["swing_symbols"], "스윙 실험") if grp.startswith("스윙 실험") else (all_syms, "전체"))
        fig, n_cnt = build_correlation_heatmap(ohlcv_df, syms, label)
        st.plotly_chart(fig, width="stretch")
        if n_cnt > 14:
            st.caption("15종목 이상일 때는 셀 숫자를 생략하고 마우스 오버로 표시합니다.")

    elif chart_mode == "상대성과 비교":
        if ohlcv_df.empty:
            st.info("일봉 시세 자료가 없습니다.")
            return
        avail = sorted(set(ohlcv_df["symbol"].unique()))
        ordered = [s for s in all_syms if s in avail] + [s for s in avail if s not in all_syms]
        defaults = [s for s in ("VOO", "QQQM", "NVDA", "GLD") if s in ordered] or ordered[:3]
        c1, c2 = st.columns([3, 1])
        with c1:
            picks = st.multiselect("비교 종목", ordered, default=defaults, max_selections=8, format_func=ko_name, key="v32_norm_syms")
        with c2:
            win = st.select_slider("기간", ["1개월", "3개월", "6개월", "1년", "전체"], value="6개월", key="v32_norm_win")
        st.plotly_chart(build_normalized_performance(ohlcv_df, picks, win), width="stretch")

    elif chart_mode == "낙폭 추이":
        if ohlcv_df.empty:
            st.info("일봉 시세 자료가 없습니다.")
            return
        avail = sorted(set(ohlcv_df["symbol"].unique()))
        ordered = [s for s in all_syms if s in avail] + [s for s in avail if s not in all_syms]
        c1, c2 = st.columns([3, 1])
        with c1:
            picks = st.multiselect("종목 선택", ordered, default=[ordered[0]], max_selections=4, format_func=ko_name, key="v32_uw_syms")
        with c2:
            win = st.select_slider("기간", ["1개월", "3개월", "6개월", "1년", "전체"], value="1년", key="v32_uw_win")
        st.plotly_chart(build_underwater_drawdown(ohlcv_df, picks, win), width="stretch")


def render_filings_and_table_tab(bundle: dict[str, Any], currency: str) -> None:
    usd_krw = bundle.get("usd_krw")
    price_col_label = "현재가 (원)" if (currency == "KRW" and usd_krw) else "현재가 ($)"
    price_fmt = st.column_config.NumberColumn(format="%,.0f원") if (currency == "KRW" and usd_krw) else st.column_config.NumberColumn(format="$%.2f")

    st.markdown('<div class="sr-section-title">주요 공시 (개별 기업·실물 신탁)</div>', unsafe_allow_html=True)
    filings_df = bundle["filings_df"]
    umbrella_map = bundle["umbrella_map"]
    if filings_df is None or filings_df.empty:
        st.info("표시할 공시 자료가 없습니다.")
    else:
        df = filings_df.copy()
        df["symbol"] = df["symbol"].astype(str).str.strip().str.upper() if "symbol" in df.columns else ""
        df["entity_type"] = df["entity_type"].astype(str).str.strip().str.lower() if "entity_type" in df.columns else ""
        is_umb = df.apply(lambda r: umbrella_map[r["symbol"]] if r["symbol"] in umbrella_map else (r["entity_type"] in {"etf", "umbrella_trust"}), axis=1)
        op_df = df[~is_umb].copy()
        umb_df = df[is_umb].copy()

        if not op_df.empty:
            if "filing_date" in op_df.columns:
                op_df = op_df.sort_values(["filing_date", "symbol"], ascending=[False, True], na_position="last")
            view = pd.DataFrame({
                "종목명": op_df["symbol"].map(ko_name),
                "티커": op_df["symbol"],
                "구분": op_df["entity_type"].map(lambda v: ENTITY_KO.get(v, "기업")),
                "서식": op_df["form"] if "form" in op_df.columns else "",
                "제출일": op_df["filing_date"] if "filing_date" in op_df.columns else "",
                "원문": op_df["sec_url"] if "sec_url" in op_df.columns else "",
            })
            st.dataframe(view, width="stretch", hide_index=True, column_config={"원문": st.column_config.LinkColumn("원문", display_text="열기")})
        else:
            st.info("표시할 개별 기업 공시가 없습니다.")

        if not umb_df.empty:
            cnts = umb_df.groupby("symbol").size().sort_index()
            st.caption("ETF 공시 요약: 총 " + str(len(umb_df)) + "건 (" + ", ".join(f"{ko_name(s)} {c}건" for s, c in cnts.items()) + ")")

    st.markdown('<div class="sr-section-title">전체 종목 지표표 (24종목)</div>', unsafe_allow_html=True)
    ind_df = bundle["indicators_df"]
    if ind_df.empty:
        st.info("지표 자료가 없습니다.")
    else:
        grp_filter = st.radio("구분", ["전체", "장기 코어", "스윙 실험"], horizontal=True, key="v32_full_tbl_grp")
        sub = ind_df.copy()
        if grp_filter == "장기 코어":
            sub = sub[sub["symbol"].isin(bundle["core_symbols"])]
        elif grp_filter == "스윙 실험":
            sub = sub[sub["symbol"].isin(bundle["swing_symbols"])]

        table_df = pd.DataFrame({
            "종목명": sub["symbol"].map(ko_name),
            "티커": sub["symbol"],
            "구분": sub["group"],
            "판정": sub["판정"],
            price_col_label: sub["close"].map(lambda v: convert_price(v, currency, usd_krw)) if "close" in sub.columns else None,
            "일간 수익률": sub["daily_return_pct"] if "daily_return_pct" in sub.columns else None,
            "20일 변동성": sub["vol_20d_ann_pct"] if "vol_20d_ann_pct" in sub.columns else None,
            "거래량 비율": sub["vol_ratio_20d"] if "vol_ratio_20d" in sub.columns else None,
            "52주 낙폭": sub["drawdown_52w_pct"] if "drawdown_52w_pct" in sub.columns else None,
            "상태": sub["상태"],
        }).sort_values("52주 낙폭", ascending=True, na_position="last")

        st.dataframe(
            table_df,
            width="stretch",
            hide_index=True,
            column_config={
                price_col_label: price_fmt,
                "일간 수익률": st.column_config.NumberColumn(format="%.2f%%"),
                "20일 변동성": st.column_config.NumberColumn(format="%.2f%%"),
                "거래량 비율": st.column_config.NumberColumn(format="%.2f배"),
                "52주 낙폭": st.column_config.NumberColumn(format="%.2f%%"),
            },
        )
        st.caption("상장 기간이 짧은 종목(우주 혁신 ETF)은 52주 낙폭 계산에서 제외됩니다.")


def main() -> None:
    st.set_page_config(page_title="Stock Radar", page_icon="🌿", layout="wide")
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

    bundle = load_all_bundle()
    status_line = html.escape(build_status_strip(bundle))

    # 미니멀 상단 바: 좌측 타이틀 + 우측 날짜/환율 + KRW / USD 토글
    hdr_l, hdr_r = st.columns([5, 1.3], vertical_alignment="center")
    with hdr_l:
        st.markdown(
            f'<div class="sr-brand-title">Stock Radar</div>'
            f'<div class="sr-brand-meta">{status_line}</div>',
            unsafe_allow_html=True,
        )
    with hdr_r:
        currency = st.radio(
            "통화",
            options=["KRW", "USD"],
            index=0,
            horizontal=True,
            label_visibility="collapsed",
            key="v32_currency",
        )

    # 환율 미조회 시 안전 안내
    if currency == "KRW" and not bundle.get("usd_krw"):
        currency = "USD"
        st.caption("실시간 환율을 불러오지 못해 USD로 표시합니다.")

    tab_home, tab_swing, tab_charts, tab_all = st.tabs(["홈", "스윙 점검", "차트 분석", "공시·전체표"])

    with tab_home:
        render_home_tab(bundle, currency)
    with tab_swing:
        render_swing_tab(bundle, currency)
    with tab_charts:
        render_charts_tab(bundle, currency)
    with tab_all:
        render_filings_and_table_tab(bundle, currency)

    st.markdown(
        '<div class="sr-footer">교육·검증용 모니터링 도구이며 투자 자문이나 매매 권유가 아닙니다.</div>',
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
