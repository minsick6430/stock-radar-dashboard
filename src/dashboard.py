"""stock-radar 읽기 전용 Streamlit 리서치 대시보드 (v2.3 · 신선도 배지·로컬/클라우드 겸용).

특징:
- 기관형 White & Navy 리서치 리포트 테마 (.streamlit/config.toml + 커스텀 CSS)
- 5종 Plotly 인터랙티브 차트:
  1) 캔들스틱 + 이동평균(SMA20/50) + 거래량 서브차트
  2) 변동성 vs 52주 낙폭 산점도 (Risk–Drawdown Scatter)
  3) 일간 수익률 상관관계 히트맵 (Correlation Heatmap)
  4) 정규화 수익률 비교 (기준=100 멀티 라인)
  5) 낙폭 곡선 (Underwater Drawdown Area Chart)
- 완전 읽기 전용 (외부 API 호출 0회, API 키/환경변수 불필요, 주문 제출 기능 없음)
- 기존 stock-radar/ 스크립트를 수정하지 않고 data/processed/ 및 config/ 산출물만 조회
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import html
import json
import sqlite3
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

# ---------------------------------------------------------------------------
# 경로 및 상수
# ---------------------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT_DIR / "config"
PROCESSED_DIR = ROOT_DIR / "data" / "processed"
CLOUD_DIR = ROOT_DIR / "data" / "cloud"

CORE_TICKERS_PATH = CONFIG_DIR / "tickers.json"
SWING_TICKERS_PATH = CONFIG_DIR / "tickers_swing.json"
SEC_TARGETS_PATH = CONFIG_DIR / "sec_targets.json"
SEC_TARGETS_SWING_PATH = CONFIG_DIR / "sec_targets_swing.json"

DB_CANDIDATES = (
    PROCESSED_DIR / "market.db",
    ROOT_DIR / "data" / "market.db",
)
BARS_SNAPSHOT_NAME = "bars_daily_snapshot.csv"

def resolve_data_file(filename: str, base_dir: Path | None = None) -> tuple[Path | None, str]:
    """data/processed/ 우선 조회 후 없으면 data/cloud/ 스냅샷으로 폴백합니다."""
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

def load_ohlcv_with_fallback(base_dir: Path | None = None) -> tuple[pd.DataFrame, str]:
    """로컬 market.db 우선, 없으면 data/cloud/bars_daily_snapshot.csv를 읽습니다."""
    db_path = find_local_market_db(base_dir)
    if db_path is not None:
        df = load_all_ohlcv(db_path)
        if not df.empty:
            return df, "local"

    root = base_dir or ROOT_DIR
    snap_path = root / "data" / "cloud" / BARS_SNAPSHOT_NAME
    if snap_path.is_file():
        try:
            df = pd.read_csv(snap_path, encoding="utf-8-sig")
            if df.empty or not {"symbol", "date", "close"}.issubset(df.columns):
                return pd.DataFrame(), "missing"
            df["symbol"] = df["symbol"].astype(str).str.strip().str.upper()
            df["date"] = pd.to_datetime(df["date"].astype(str).str[:10], errors="coerce")
            for num_col in ("open", "high", "low", "close", "volume"):
                if num_col in df.columns:
                    df[num_col] = pd.to_numeric(df[num_col], errors="coerce")
                elif num_col in ("open", "high", "low"):
                    df[num_col] = df["close"]
                else:
                    df[num_col] = 0.0
            df = (
                df.dropna(subset=["date", "close"])
                .drop_duplicates(subset=["symbol", "date"], keep="last")
                .sort_values(["symbol", "date"])
                .reset_index(drop=True)
            )
            return df, "cloud"
        except Exception:
            return pd.DataFrame(), "missing"
    return pd.DataFrame(), "missing"

# White & Navy 기관형 팔레트
BG_PAGE = "#F6F8FB"
BG_CARD = "#FFFFFF"
NAVY_PRIMARY = "#0F2744"
SLATE_BLUE = "#2B5B84"
STEEL_BLUE = "#4F7FA8"
BORDER_HAIRLINE = "#DDE4EE"
TEXT_PRIMARY = "#14213D"
TEXT_MUTED = "#5A6B82"

COLOR_UP = "#0D7A5F"        # 절제된 에메랄드 (양봉/상승)
COLOR_DOWN = "#B43C3C"      # 절제된 크림슨 (음봉/하락)
COLOR_SMA20 = "#D97706"     # 앰버
COLOR_SMA50 = "#2B5B84"     # 슬레이트 블루

DECISION_ORDER = ["PLAN_BUY", "CAPPED", "BLOCKED", "SKIP"]
DECISION_COLORS = {
    "PLAN_BUY": "#0D7A5F",
    "CAPPED": "#B45309",
    "BLOCKED": "#B43C3C",
    "SKIP": "#64748B",
}
DECISION_BG = {
    "PLAN_BUY": "#E6F4F0",
    "CAPPED": "#FEF3C7",
    "BLOCKED": "#FDECEC",
    "SKIP": "#EEF2F6",
}
GROUP_COLORS = {
    "장기 코어": NAVY_PRIMARY,
    "스윙 실험": "#0D9488",
    "공통": "#D97706",
    "기타": "#64748B",
}
SERIES_PALETTE = [
    "#0F2744",
    "#2B5B84",
    "#0D7A5F",
    "#D97706",
    "#B43C3C",
    "#6B5B95",
    "#4A7C59",
    "#7A8CA3",
]

LOOKBACK_DAYS = {
    "1M": 31,
    "3M": 92,
    "6M": 183,
    "1Y": 366,
    "ALL": None,
}

CUSTOM_CSS = f"""
<style>
    .stApp {{
        background-color: {BG_PAGE};
        color: {TEXT_PRIMARY};
    }}
    .block-container {{
        padding-top: 1.4rem;
        padding-bottom: 2.2rem;
        max-width: 1380px;
    }}
    .sr-header {{
        background: {BG_CARD};
        border: 1px solid {BORDER_HAIRLINE};
        border-top: 4px solid {NAVY_PRIMARY};
        border-radius: 6px;
        padding: 18px 24px 16px 24px;
        margin-bottom: 14px;
    }}
    .sr-kicker {{
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        color: {SLATE_BLUE};
        margin-bottom: 4px;
    }}
    .sr-title {{
        font-size: 1.55rem;
        font-weight: 700;
        color: {NAVY_PRIMARY};
        margin: 0 0 4px 0;
        line-height: 1.25;
    }}
    .sr-subtitle {{
        font-size: 0.85rem;
        color: {TEXT_MUTED};
        margin: 0;
    }}
    .sr-kpi-grid {{
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 12px;
        margin-bottom: 18px;
    }}
    .sr-kpi-card {{
        background: {BG_CARD};
        border: 1px solid {BORDER_HAIRLINE};
        border-top: 2px solid {NAVY_PRIMARY};
        border-radius: 6px;
        padding: 12px 16px;
    }}
    .sr-kpi-label {{
        font-size: 0.76rem;
        font-weight: 600;
        color: {TEXT_MUTED};
        margin-bottom: 4px;
    }}
    .sr-kpi-value {{
        font-size: 1.32rem;
        font-weight: 700;
        color: {NAVY_PRIMARY};
        font-variant-numeric: tabular-nums;
        line-height: 1.2;
    }}
    .sr-kpi-meta {{
        font-size: 0.75rem;
        color: {TEXT_MUTED};
        margin-top: 4px;
        font-variant-numeric: tabular-nums;
    }}
    .sr-section-title {{
        font-size: 1.02rem;
        font-weight: 700;
        color: {NAVY_PRIMARY};
        margin: 8px 0 6px 0;
        padding-bottom: 4px;
        border-bottom: 1px solid {BORDER_HAIRLINE};
    }}
    .sr-card {{
        background: {BG_CARD};
        border: 1px solid {BORDER_HAIRLINE};
        border-radius: 6px;
        padding: 14px 16px;
        margin-bottom: 12px;
    }}
    .sr-badge-row {{
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        margin: 6px 0 12px 0;
    }}
    .sr-badge {{
        display: inline-flex;
        align-items: center;
        gap: 6px;
        padding: 4px 10px;
        border-radius: 4px;
        font-size: 0.78rem;
        font-weight: 700;
        font-variant-numeric: tabular-nums;
        border: 1px solid transparent;
    }}
    .sr-badge-plan-buy {{
        color: {DECISION_COLORS["PLAN_BUY"]};
        background: {DECISION_BG["PLAN_BUY"]};
        border-color: #B7DFD2;
    }}
    .sr-badge-capped {{
        color: {DECISION_COLORS["CAPPED"]};
        background: {DECISION_BG["CAPPED"]};
        border-color: #FCD34D;
    }}
    .sr-badge-blocked {{
        color: {DECISION_COLORS["BLOCKED"]};
        background: {DECISION_BG["BLOCKED"]};
        border-color: #F2B8B8;
    }}
    .sr-mode-pill {{
        display: inline-block;
        margin-left: 10px;
        padding: 2px 8px;
        border-radius: 999px;
        font-size: 0.72rem;
        font-weight: 700;
        vertical-align: middle;
        border: 1px solid #CBD5E1;
    }}
    .sr-mode-cloud {{
        background: #E0F2FE;
        color: #0369A1;
        border-color: #BAE6FD;
    }}
    .sr-freshness {{
        margin-top: 8px;
        font-size: 0.78rem;
        color: {SLATE_BLUE};
        font-weight: 600;
        font-variant-numeric: tabular-nums;
    }}
    .sr-mode-local {{
        background: #E6F4F0;
        color: #0D7A5F;
        border-color: #B7DFD2;
    }}
    .sr-badge-skip {{
        color: {DECISION_COLORS["SKIP"]};
        background: {DECISION_BG["SKIP"]};
        border-color: #D5DCE4;
    }}
    .sr-footer {{
        margin-top: 24px;
        padding-top: 10px;
        border-top: 1px solid {BORDER_HAIRLINE};
        font-size: 0.78rem;
        color: {TEXT_MUTED};
    }}
    div[data-testid="stTabs"] button[role="tab"] {{
        font-weight: 600;
        font-size: 0.88rem;
        color: {TEXT_MUTED};
        padding: 8px 14px;
    }}
    div[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {{
        color: {NAVY_PRIMARY};
        border-bottom-color: {NAVY_PRIMARY};
    }}
    div[data-testid="stDataFrame"] {{
        background: {BG_CARD};
        border: 1px solid {BORDER_HAIRLINE};
        border-radius: 6px;
        font-variant-numeric: tabular-nums;
    }}
    @media (max-width: 900px) {{
        .sr-kpi-grid {{
            grid-template-columns: repeat(2, minmax(0, 1fr));
        }}
    }}
</style>
"""


# ---------------------------------------------------------------------------
# 데이터 로더 (완전 읽기 전용)
# ---------------------------------------------------------------------------
def load_json_safe(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        with path.open("r", encoding="utf-8-sig") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def load_csv_safe(path: Path) -> pd.DataFrame | None:
    if not path.is_file():
        return None
    try:
        df = pd.read_csv(path, encoding="utf-8-sig")
        return df if not df.empty else pd.DataFrame(columns=df.columns)
    except Exception:
        return None


def load_text_safe(path: Path) -> str | None:
    if not path.is_file():
        return None
    try:
        return path.read_text(encoding="utf-8-sig")
    except OSError:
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


def load_umbrella_map() -> dict[str, bool]:
    mapping: dict[str, bool] = {}
    for cfg_path in (SEC_TARGETS_PATH, SEC_TARGETS_SWING_PATH):
        payload = load_json_safe(cfg_path)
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


def _connect_ro(db_path: Path) -> sqlite3.Connection:
    ro_uri = f"{db_path.resolve().as_uri()}?mode=ro"
    return sqlite3.connect(ro_uri, uri=True)


def load_all_ohlcv(db_path: Path) -> pd.DataFrame:
    """market.db의 bars 테이블 전체 OHLCV 데이터를 읽기 전용으로 불러옵니다."""
    if not db_path.is_file():
        return pd.DataFrame()
    conn: sqlite3.Connection | None = None
    try:
        conn = _connect_ro(db_path)
        cur = conn.cursor()
        tables = {
            row[0]
            for row in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        if "bars" not in tables:
            return pd.DataFrame()

        cols = {row[1] for row in cur.execute("PRAGMA table_info(bars)").fetchall()}
        if not {"symbol", "bar_ts_utc", "close"}.issubset(cols):
            return pd.DataFrame()

        select_cols = ["symbol", "bar_ts_utc"]
        for opt in ("open", "high", "low", "close", "volume"):
            if opt in cols:
                select_cols.append(opt)

        if "timeframe" in cols:
            df = pd.read_sql_query(
                f"""
                SELECT {", ".join(select_cols)}
                FROM bars
                WHERE timeframe = '1Day'
                ORDER BY symbol ASC, bar_ts_utc ASC
                """,
                conn,
            )
            if df.empty:
                df = pd.read_sql_query(
                    f"""
                    SELECT {", ".join(select_cols)}
                    FROM bars
                    ORDER BY symbol ASC, bar_ts_utc ASC
                    """,
                    conn,
                )
        else:
            df = pd.read_sql_query(
                f"""
                SELECT {", ".join(select_cols)}
                FROM bars
                ORDER BY symbol ASC, bar_ts_utc ASC
                """,
                conn,
            )

        if df.empty:
            return pd.DataFrame()

        df["symbol"] = df["symbol"].astype(str).str.strip().str.upper()
        df["date"] = pd.to_datetime(df["bar_ts_utc"].astype(str).str[:10], errors="coerce")
        for num_col in ("open", "high", "low", "close", "volume"):
            if num_col in df.columns:
                df[num_col] = pd.to_numeric(df[num_col], errors="coerce")
            elif num_col in ("open", "high", "low"):
                df[num_col] = df["close"]
            elif num_col == "volume":
                df[num_col] = 0.0

        df = (
            df.dropna(subset=["date", "close"])
            .drop_duplicates(subset=["symbol", "date"], keep="last")
            .sort_values(["symbol", "date"])
            .reset_index(drop=True)
        )
        return df
    except sqlite3.Error:
        return pd.DataFrame()
    finally:
        if conn is not None:
            conn.close()


def enrich_indicators(
    indicators_df: pd.DataFrame | None,
    core_list: list[dict[str, str]],
    swing_list: list[dict[str, str]],
    paper_plan: dict[str, Any] | None,
) -> pd.DataFrame:
    core_set = {item["symbol"] for item in core_list}
    swing_set = {item["symbol"] for item in swing_list}
    role_map = {item["symbol"]: item["role"] for item in core_list + swing_list}

    decision_map: dict[str, str] = {}
    if paper_plan:
        for row in paper_plan.get("evaluations", []) or []:
            if isinstance(row, dict) and row.get("symbol"):
                decision_map[str(row["symbol"]).strip().upper()] = str(row.get("decision", "")).upper()

    if indicators_df is None or indicators_df.empty:
        rows = []
        for item in core_list:
            sym = item["symbol"]
            rows.append({
                "symbol": sym,
                "group": "장기 코어",
                "role": item["role"],
                "swing_decision": decision_map.get(sym, "코어"),
            })
        for item in swing_list:
            sym = item["symbol"]
            if sym not in core_set:
                rows.append({
                    "symbol": sym,
                    "group": "스윙 실험",
                    "role": item["role"],
                    "swing_decision": decision_map.get(sym, "미평가"),
                })
        return pd.DataFrame(rows)

    df = indicators_df.copy()
    if "symbol" in df.columns:
        df["symbol"] = df["symbol"].astype(str).str.strip().str.upper()

    def _resolve_group(sym: str) -> str:
        if sym in core_set and sym in swing_set:
            return "공통"
        if sym in core_set:
            return "장기 코어"
        if sym in swing_set:
            return "스윙 실험"
        return "기타"

    df["group"] = df["symbol"].map(_resolve_group)
    df["role"] = df["symbol"].map(lambda s: role_map.get(s, ""))
    df["swing_decision"] = df["symbol"].map(
        lambda s: decision_map[s] if s in decision_map else ("코어" if s in core_set else "미평가")
    )

    for col in ("close", "daily_return_pct", "vol_20d_ann_pct", "drawdown_52w_pct", "bars_count"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    return df


def slice_by_lookback(df: pd.DataFrame, window: str) -> pd.DataFrame:
    if df.empty or window not in LOOKBACK_DAYS or LOOKBACK_DAYS[window] is None:
        return df.copy()
    end_date = df["date"].max()
    cutoff = end_date - timedelta(days=LOOKBACK_DAYS[window])
    return df[df["date"] >= cutoff].copy()


def format_status_label(status: str | None) -> str:
    if not status:
        return "파일 없음"
    s = str(status).upper()
    return {
        "OK": "정상 (OK)",
        "PARTIAL": "일부 누락",
        "WARN": "경고 (WARN)",
        "FAILED": "실패 (FAILED)",
    }.get(s, s)


# ---------------------------------------------------------------------------
# 공통 Plotly 레이아웃 헬퍼
# ---------------------------------------------------------------------------
def _apply_research_layout(
    fig: go.Figure,
    title: str = "",
    height: int = 420,
    margin: dict[str, int] | None = None,
) -> go.Figure:
    fig.update_layout(
        template="plotly_white",
        title=dict(
            text=title,
            font=dict(size=14, color=NAVY_PRIMARY, family="Inter, Pretendard, sans-serif"),
            x=0.01,
            xanchor="left",
        )
        if title
        else None,
        paper_bgcolor=BG_CARD,
        plot_bgcolor=BG_CARD,
        font=dict(color=TEXT_PRIMARY, size=12, family="Inter, Pretendard, sans-serif"),
        height=height,
        margin=margin or dict(l=48, r=24, t=44, b=42),
        hoverlabel=dict(bgcolor=NAVY_PRIMARY, font_color="#FFFFFF", font_size=12, bordercolor=NAVY_PRIMARY),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1.0,
            font=dict(size=11, color=TEXT_MUTED),
        ),
    )
    return fig


# ---------------------------------------------------------------------------
# 5종 Plotly 인터랙티브 차트 빌더 (순수 함수 — 단독 테스트 가능)
# ---------------------------------------------------------------------------
def build_candlestick_figure(
    ohlcv_df: pd.DataFrame,
    symbol: str,
    window: str = "6M",
) -> go.Figure:
    """차트 1: 캔들스틱 + 이동평균(SMA20/50) + 거래량 서브차트."""
    df = ohlcv_df[ohlcv_df["symbol"] == symbol].copy().sort_values("date")
    if df.empty:
        fig = go.Figure()
        return _apply_research_layout(fig, title=f"{symbol} 데이터 없음", height=420)

    # 전체 히스토리 기준으로 SMA20/50 계산 후 기간 슬라이싱
    df["sma20"] = df["close"].rolling(window=20, min_periods=20).mean()
    df["sma50"] = df["close"].rolling(window=50, min_periods=50).mean()
    df = slice_by_lookback(df, window)

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.05,
        row_heights=[0.74, 0.26],
    )

    fig.add_trace(
        go.Candlestick(
            x=df["date"],
            open=df["open"],
            high=df["high"],
            low=df["low"],
            close=df["close"],
            name=symbol,
            increasing_line_color=COLOR_UP,
            decreasing_line_color=COLOR_DOWN,
            increasing_fillcolor=COLOR_UP,
            decreasing_fillcolor=COLOR_DOWN,
        ),
        row=1,
        col=1,
    )

    if df["sma20"].notna().any():
        fig.add_trace(
            go.Scatter(
                x=df["date"],
                y=df["sma20"],
                mode="lines",
                name="SMA 20",
                line=dict(color=COLOR_SMA20, width=1.6),
                hovertemplate="SMA 20: $%{y:,.2f}<extra></extra>",
            ),
            row=1,
            col=1,
        )

    if df["sma50"].notna().any():
        fig.add_trace(
            go.Scatter(
                x=df["date"],
                y=df["sma50"],
                mode="lines",
                name="SMA 50",
                line=dict(color=COLOR_SMA50, width=1.6),
                hovertemplate="SMA 50: $%{y:,.2f}<extra></extra>",
            ),
            row=1,
            col=1,
        )

    bar_colors = [
        "rgba(13, 122, 95, 0.45)" if c >= o else "rgba(180, 60, 60, 0.45)"
        for o, c in zip(df["open"].fillna(df["close"]), df["close"])
    ]
    fig.add_trace(
        go.Bar(
            x=df["date"],
            y=df["volume"].fillna(0),
            name="거래량",
            marker_color=bar_colors,
            hovertemplate="거래량: %{y:,.0f}<extra></extra>",
        ),
        row=2,
        col=1,
    )

    fig.update_xaxes(rangeslider_visible=False, showgrid=True, gridcolor="#EDF1F7", row=1, col=1)
    fig.update_xaxes(showgrid=True, gridcolor="#EDF1F7", row=2, col=1)
    fig.update_yaxes(title_text="가격 ($)", tickprefix="$", showgrid=True, gridcolor="#EDF1F7", row=1, col=1)
    fig.update_yaxes(title_text="거래량", showgrid=True, gridcolor="#EDF1F7", row=2, col=1)

    _apply_research_layout(
        fig,
        title=f"{symbol} 일봉 차트 · SMA 20/50 · 거래량 ({window})",
        height=500,
        margin=dict(l=56, r=24, t=52, b=36),
    )
    fig.update_layout(hovermode="x unified")
    return fig


def build_risk_drawdown_scatter(
    indicators_df: pd.DataFrame,
    color_by: str = "group",
) -> tuple[go.Figure, list[str]]:
    """차트 2: 변동성 vs 52주 낙폭 산점도 (Risk–Drawdown Scatter).

    Returns:
        (Plotly Figure, NaN 등으로 제외된 종목 리스트)
    """
    if indicators_df.empty or not {"symbol", "vol_20d_ann_pct", "drawdown_52w_pct"}.issubset(indicators_df.columns):
        return _apply_research_layout(go.Figure(), title="변동성 vs 52주 낙폭 산점도 (데이터 없음)", height=420), []

    df = indicators_df.copy()
    valid_mask = df["vol_20d_ann_pct"].notna() & df["drawdown_52w_pct"].notna()
    excluded = sorted(df.loc[~valid_mask, "symbol"].dropna().astype(str).unique().tolist())
    plot_df = df.loc[valid_mask].copy()

    fig = go.Figure()
    if plot_df.empty:
        return _apply_research_layout(fig, title="변동성 vs 52주 낙폭 산점도 (유효 데이터 없음)", height=420), excluded

    if color_by == "swing_decision":
        cat_col = "swing_decision"
        color_map = {
            **DECISION_COLORS,
            "코어": NAVY_PRIMARY,
            "미평가": "#94A3B8",
        }
        cat_order = ["PLAN_BUY", "CAPPED", "BLOCKED", "SKIP", "코어", "미평가"]
    else:
        cat_col = "group"
        color_map = GROUP_COLORS
        cat_order = ["장기 코어", "스윙 실험", "공통", "기타"]

    present_cats = [c for c in cat_order if c in set(plot_df[cat_col].astype(str))]
    for c in sorted(set(plot_df[cat_col].astype(str))):
        if c not in present_cats:
            present_cats.append(c)

    for cat in present_cats:
        sub = plot_df[plot_df[cat_col].astype(str) == cat]
        if sub.empty:
            continue
        customdata = list(
            zip(
                sub["symbol"].astype(str),
                sub["group"].astype(str),
                sub["swing_decision"].astype(str),
                sub["close"].fillna(0.0) if "close" in sub.columns else [0.0] * len(sub),
            )
        )
        fig.add_trace(
            go.Scatter(
                x=sub["vol_20d_ann_pct"],
                y=sub["drawdown_52w_pct"],
                mode="markers+text",
                name=cat,
                text=sub["symbol"],
                textposition="top center",
                textfont=dict(size=10, color=TEXT_PRIMARY),
                marker=dict(
                    size=11,
                    color=color_map.get(cat, STEEL_BLUE),
                    line=dict(color="#FFFFFF", width=1.2),
                    opacity=0.92,
                ),
                customdata=customdata,
                hovertemplate=(
                    "<b>%{customdata[0]}</b> (%{customdata[1]})<br>"
                    "판정: %{customdata[2]}<br>"
                    "종가: $%{customdata[3]:,.2f}<br>"
                    "20D 연환산 변동성: %{x:.2f}%<br>"
                    "52주 낙폭: %{y:.2f}%<extra></extra>"
                ),
            )
        )

    fig.add_hline(y=-15.0, line_dash="dot", line_color="#94A3B8", line_width=1)
    fig.add_annotation(
        xref="paper",
        x=0.99,
        y=-15.0,
        yshift=8,
        xanchor="right",
        showarrow=False,
        text="스윙 기준선 (-15%)",
        font=dict(size=10, color=TEXT_MUTED),
    )

    fig.update_xaxes(title_text="20일 연환산 변동성 (%)", ticksuffix="%", showgrid=True, gridcolor="#EDF1F7", zeroline=False)
    fig.update_yaxes(title_text="52주 고점 대비 낙폭 (%)", ticksuffix="%", showgrid=True, gridcolor="#EDF1F7", zeroline=True, zerolinecolor=BORDER_HAIRLINE)

    _apply_research_layout(
        fig,
        title="리스크–낙폭 포지셔닝 (20D 변동성 vs 52주 낙폭)",
        height=440,
        margin=dict(l=58, r=24, t=54, b=46),
    )
    return fig, excluded


def build_correlation_heatmap(
    ohlcv_df: pd.DataFrame,
    symbols: list[str],
    group_label: str = "전체",
) -> tuple[go.Figure, int]:
    """차트 3: 일간 수익률 상관관계 히트맵."""
    sub = ohlcv_df[ohlcv_df["symbol"].isin(symbols)].copy()
    if sub.empty:
        return _apply_research_layout(go.Figure(), title=f"일간 수익률 상관관계 ({group_label} · 데이터 없음)", height=440), 0

    pivot = sub.pivot_table(index="date", columns="symbol", values="close", aggfunc="last").sort_index()
    returns = pivot.pct_change(fill_method=None).dropna(axis=1, how="all")

    # 최소 5거래일 이상 겹치는 종목만 유지
    keep_cols = [c for c in returns.columns if returns[c].notna().sum() >= 5]
    returns = returns[keep_cols]
    if returns.shape[1] < 2:
        return _apply_research_layout(go.Figure(), title=f"일간 수익률 상관관계 ({group_label} · 비교 종목 부족)", height=440), int(returns.shape[1])

    corr = returns.corr().round(2)
    ordered_syms = [s for s in symbols if s in corr.columns] + [s for s in corr.columns if s not in symbols]
    corr = corr.loc[ordered_syms, ordered_syms]

    n_syms = len(ordered_syms)
    show_text = n_syms <= 14

    heatmap_kwargs: dict[str, Any] = dict(
        z=corr.values,
        x=ordered_syms,
        y=ordered_syms,
        zmin=-1.0,
        zmax=1.0,
        zmid=0.0,
        colorscale=[
            [0.0, "#1D4E89"],
            [0.5, "#FFFFFF"],
            [1.0, "#B43C3C"],
        ],
        colorbar=dict(title="상관계수", thickness=14, len=0.88),
        hovertemplate="%{y} vs %{x}<br>상관계수: %{z:.2f}<extra></extra>",
    )
    if show_text:
        heatmap_kwargs["text"] = corr.values
        heatmap_kwargs["texttemplate"] = "%{text:.2f}"
        heatmap_kwargs["textfont"] = dict(size=10, color=TEXT_PRIMARY)

    fig = go.Figure(data=go.Heatmap(**heatmap_kwargs))
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(side="bottom", tickangle=-35)

    _apply_research_layout(
        fig,
        title=f"일간 수익률 상관관계 히트맵 — {group_label} ({n_syms}종목)",
        height=max(460, min(680, 26 * n_syms + 140)),
        margin=dict(l=64, r=32, t=54, b=64),
    )
    return fig, n_syms


def build_normalized_performance_figure(
    ohlcv_df: pd.DataFrame,
    symbols: list[str],
    window: str = "6M",
) -> go.Figure:
    """차트 4: 정규화 수익률 비교 (기간 시작일 기준=100 멀티 라인)."""
    if not symbols or ohlcv_df.empty:
        return _apply_research_layout(go.Figure(), title="정규화 수익률 비교 (종목/데이터 없음)", height=420)

    sub = ohlcv_df[ohlcv_df["symbol"].isin(symbols)].copy()
    if sub.empty:
        return _apply_research_layout(go.Figure(), title="정규화 수익률 비교 (데이터 없음)", height=420)

    sub = slice_by_lookback(sub, window)
    fig = go.Figure()

    for idx, sym in enumerate(symbols):
        s_df = sub[sub["symbol"] == sym].sort_values("date")
        if s_df.empty:
            continue
        base_close = float(s_df["close"].iloc[0])
        if base_close <= 0:
            continue
        norm_series = (s_df["close"] / base_close) * 100.0
        fig.add_trace(
            go.Scatter(
                x=s_df["date"],
                y=norm_series,
                mode="lines",
                name=sym,
                line=dict(color=SERIES_PALETTE[idx % len(SERIES_PALETTE)], width=2.0),
                hovertemplate=f"<b>{sym}</b>: %{{y:.2f}} (기준=100)<extra></extra>",
            )
        )

    fig.add_hline(y=100.0, line_dash="dot", line_color="#94A3B8", line_width=1)
    fig.update_xaxes(showgrid=True, gridcolor="#EDF1F7")
    fig.update_yaxes(title_text="지수 (기준=100)", showgrid=True, gridcolor="#EDF1F7")

    _apply_research_layout(
        fig,
        title=f"정규화 수익률 비교 (시작일 기준 = 100, {window})",
        height=430,
        margin=dict(l=54, r=24, t=54, b=40),
    )
    fig.update_layout(hovermode="x unified")
    return fig


def build_underwater_drawdown_figure(
    ohlcv_df: pd.DataFrame,
    symbols: list[str],
    window: str = "ALL",
) -> go.Figure:
    """차트 5: 낙폭 곡선 (Underwater Drawdown Area Chart)."""
    if not symbols or ohlcv_df.empty:
        return _apply_research_layout(go.Figure(), title="낙폭 곡선 (데이터 없음)", height=340)

    sub = ohlcv_df[ohlcv_df["symbol"].isin(symbols)].copy()
    if sub.empty:
        return _apply_research_layout(go.Figure(), title="낙폭 곡선 (데이터 없음)", height=340)

    fig = go.Figure()
    is_single = len(symbols) == 1

    for idx, sym in enumerate(symbols):
        s_df = sub[sub["symbol"] == sym].sort_values("date").copy()
        if s_df.empty:
            continue
        # 전체 히스토리 고점 대비 계산 후 기간 슬라이싱
        running_peak = s_df["close"].cummax()
        s_df["dd_pct"] = ((s_df["close"] / running_peak) - 1.0) * 100.0
        s_df = slice_by_lookback(s_df, window)
        if s_df.empty:
            continue

        line_color = COLOR_DOWN if is_single else SERIES_PALETTE[idx % len(SERIES_PALETTE)]
        trace_kwargs: dict[str, Any] = dict(
            x=s_df["date"],
            y=s_df["dd_pct"],
            mode="lines",
            name=sym,
            line=dict(color=line_color, width=1.8),
            hovertemplate=f"<b>{sym}</b> 낙폭: %{{y:.2f}}%<extra></extra>",
        )
        if is_single:
            trace_kwargs["fill"] = "tozeroy"
            trace_kwargs["fillcolor"] = "rgba(180, 60, 60, 0.14)"
        else:
            trace_kwargs["fill"] = "tozeroy" if idx == 0 else "none"
            if idx == 0:
                trace_kwargs["fillcolor"] = "rgba(15, 39, 68, 0.08)"

        fig.add_trace(go.Scatter(**trace_kwargs))

    fig.add_hline(y=0.0, line_color=BORDER_HAIRLINE, line_width=1)
    fig.update_xaxes(showgrid=True, gridcolor="#EDF1F7")
    fig.update_yaxes(title_text="고점 대비 낙폭 (%)", ticksuffix="%", showgrid=True, gridcolor="#EDF1F7")

    _apply_research_layout(
        fig,
        title=f"낙폭 곡선 (Underwater Drawdown, {window})",
        height=330,
        margin=dict(l=54, r=24, t=50, b=36),
    )
    fig.update_layout(hovermode="x unified")
    return fig


# ---------------------------------------------------------------------------
# UI 렌더링 헬퍼
# ---------------------------------------------------------------------------
def build_table_column_config() -> dict[str, Any]:
    return {
        "symbol": st.column_config.TextColumn("종목"),
        "group": st.column_config.TextColumn("그룹"),
        "swing_decision": st.column_config.TextColumn("스윙 상태"),
        "as_of_date": st.column_config.TextColumn("기준일"),
        "close": st.column_config.NumberColumn("종가 ($)", format="$%.2f"),
        "daily_return_pct": st.column_config.NumberColumn("일간 수익률", format="%.2f%%"),
        "vol_20d_ann_pct": st.column_config.NumberColumn("20D 연환산 변동성", format="%.2f%%"),
        "drawdown_52w_pct": st.column_config.NumberColumn("52주 낙폭", format="%.2f%%"),
        "history_status": st.column_config.TextColumn("히스토리"),
    }


def render_decision_badges(counts: dict[str, int]) -> None:
    css_class = {
        "PLAN_BUY": "sr-badge-plan-buy",
        "CAPPED": "sr-badge-capped",
        "BLOCKED": "sr-badge-blocked",
        "SKIP": "sr-badge-skip",
    }
    pills = "".join(
        f'<span class="sr-badge {css_class.get(k, "sr-badge-skip")}">'
        f'{html.escape(k)} · {counts.get(k, 0)}건</span>'
        for k in DECISION_ORDER
    )
    st.markdown(f'<div class="sr-badge-row">{pills}</div>', unsafe_allow_html=True)


def render_kpi_strip(
    last_status_label: str,
    last_finished: str,
    unique_total: int,
    core_count: int,
    swing_count: int,
    planned_text: str,
    plan_date: str,
) -> None:
    cards = [
        ("마지막 수집 상태", last_status_label, last_finished or "실행 이력 없음"),
        ("총 추적 종목", f"{unique_total}종목", f"코어 {core_count} · 스윙 {swing_count}"),
        ("스윙 계획 주문 (dry-run)", planned_text, f"계획일 {plan_date}" if plan_date else "미생성"),
        ("실제 / Paper 주문", "0건", "완전 읽기 전용 모드"),
    ]
    inner = "".join(
        f'<div class="sr-kpi-card">'
        f'<div class="sr-kpi-label">{html.escape(label)}</div>'
        f'<div class="sr-kpi-value">{html.escape(val)}</div>'
        f'<div class="sr-kpi-meta">{html.escape(meta)}</div>'
        f'</div>'
        for label, val, meta in cards
    )
    st.markdown(f'<div class="sr-kpi-grid">{inner}</div>', unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# 탭 렌더링
# ---------------------------------------------------------------------------
def render_summary_tab(
    indicators_df: pd.DataFrame,
    core_symbols: list[str],
    swing_symbols: list[str],
) -> None:
    ctrl_l, ctrl_r = st.columns([3, 2])
    with ctrl_l:
        group_filter = st.radio(
            "표시 그룹",
            options=["전체", f"장기 코어({len(core_symbols)})", f"스윙 실험({len(swing_symbols)})"],
            horizontal=True,
            key="summary_group_filter",
        )
    with ctrl_r:
        color_choice = st.radio(
            "산점도 색상 기준",
            options=["그룹 (core/swing)", "스윙 판정 상태"],
            horizontal=True,
            key="scatter_color_by",
        )

    if indicators_df.empty:
        st.info("`data/processed/indicators_latest.csv` 파일이 없습니다. 먼저 데이터 수집·지표 계산을 실행해 주세요.")
        return

    filtered = indicators_df.copy()
    if group_filter.startswith("장기 코어"):
        filtered = filtered[filtered["symbol"].isin(core_symbols)]
    elif group_filter.startswith("스윙 실험"):
        filtered = filtered[filtered["symbol"].isin(swing_symbols)]

    color_key = "swing_decision" if color_choice.startswith("스윙") else "group"
    fig_scatter, excluded = build_risk_drawdown_scatter(filtered, color_by=color_key)
    st.plotly_chart(fig_scatter, width="stretch")
    if excluded:
        st.caption(
            f"ℹ️ 52주 낙폭(`drawdown_52w_pct`) 또는 변동성 값이 없는 종목은 산점도에서 제외되었습니다: **{', '.join(excluded)}**"
        )

    st.markdown('<div class="sr-section-title">종목별 핵심 지표 테이블</div>', unsafe_allow_html=True)
    cols = [
        c
        for c in (
            "symbol",
            "group",
            "swing_decision",
            "as_of_date",
            "close",
            "daily_return_pct",
            "vol_20d_ann_pct",
            "drawdown_52w_pct",
            "history_status",
        )
        if c in filtered.columns
    ]
    sort_col = "drawdown_52w_pct" if "drawdown_52w_pct" in filtered.columns else "symbol"
    st.dataframe(
        filtered[cols].sort_values(sort_col, ascending=True, na_position="last"),
        width="stretch",
        hide_index=True,
        column_config=build_table_column_config(),
    )


def render_technical_tab(
    ohlcv_df: pd.DataFrame,
    all_symbols: list[str],
    role_map: dict[str, str],
    indicators_df: pd.DataFrame,
) -> None:
    if ohlcv_df.empty:
        st.info("`data/processed/market.db` 파일이 없거나 `bars` 테이블이 비어 있습니다.")
        return

    available = sorted(set(ohlcv_df["symbol"].unique()))
    ordered_syms = [s for s in all_symbols if s in available] + [s for s in available if s not in all_symbols]

    c1, c2, c3 = st.columns([3, 2, 2])
    with c1:
        selected_sym = st.selectbox(
            "분석 종목",
            options=ordered_syms,
            index=0,
            key="tech_symbol_select",
            format_func=lambda s: f"{s} — {role_map[s]}" if role_map.get(s) else s,
        )
    with c2:
        window = st.select_slider(
            "조회 기간",
            options=["1M", "3M", "6M", "1Y", "ALL"],
            value="6M",
            key="tech_window",
        )
    with c3:
        compare_syms = st.multiselect(
            "낙폭 곡선 비교 종목 (선택)",
            options=ordered_syms,
            default=[selected_sym],
            max_selections=4,
            key="uw_compare_syms",
        )

    sym_hist = ohlcv_df[ohlcv_df["symbol"] == selected_sym]
    if selected_sym == "NASA" or len(sym_hist) < 252:
        st.caption(
            f"ℹ️ **{selected_sym}** 보유 거래일: **{len(sym_hist)}일** (short_history). "
            "장기 이동평균(SMA 50) 및 52주 지표 해석 시 유의하세요."
        )

    fig_candle = build_candlestick_figure(ohlcv_df, selected_sym, window=window)
    st.plotly_chart(fig_candle, width="stretch")

    uw_targets = compare_syms if compare_syms else [selected_sym]
    fig_uw = build_underwater_drawdown_figure(ohlcv_df, uw_targets, window=window)
    st.plotly_chart(fig_uw, width="stretch")


def render_diversification_tab(
    ohlcv_df: pd.DataFrame,
    core_symbols: list[str],
    swing_symbols: list[str],
    all_symbols: list[str],
) -> None:
    if ohlcv_df.empty:
        st.info("`data/processed/market.db` 파일이 없어 상관관계 및 상대성과 차트를 표시할 수 없습니다.")
        return

    st.markdown('<div class="sr-section-title">일간 수익률 상관관계 히트맵</div>', unsafe_allow_html=True)
    hm_group = st.radio(
        "히트맵 대상 그룹",
        options=[f"전체 ({len(all_symbols)})", f"장기 코어 ({len(core_symbols)})", f"스윙 실험 ({len(swing_symbols)})"],
        horizontal=True,
        key="heatmap_group",
    )
    if hm_group.startswith("장기 코어"):
        hm_syms, hm_label = core_symbols, "장기 코어"
    elif hm_group.startswith("스윙 실험"):
        hm_syms, hm_label = swing_symbols, "스윙 실험"
    else:
        hm_syms, hm_label = all_symbols, "전체"

    fig_hm, n_plotted = build_correlation_heatmap(ohlcv_df, hm_syms, group_label=hm_label)
    st.plotly_chart(fig_hm, width="stretch")
    if n_plotted > 14:
        st.caption("ℹ️ 가독성을 위해 15종목 이상일 때는 셀 내부 숫자 라벨을 생략합니다. 마우스를 올리면 정확한 상관계수가 표시됩니다.")

    st.markdown('<div class="sr-section-title">정규화 수익률 비교 (기준 = 100)</div>', unsafe_allow_html=True)
    available = sorted(set(ohlcv_df["symbol"].unique()))
    ordered_syms = [s for s in all_symbols if s in available] + [s for s in available if s not in all_symbols]
    default_picks = [s for s in ("VOO", "QQQM", "NVDA", "GLD") if s in ordered_syms] or ordered_syms[:3]

    nc1, nc2 = st.columns([3, 1])
    with nc1:
        norm_syms = st.multiselect(
            "비교할 종목 선택 (기준일=100)",
            options=ordered_syms,
            default=default_picks,
            max_selections=8,
            key="norm_symbols",
        )
    with nc2:
        norm_window = st.select_slider(
            "비교 기간",
            options=["1M", "3M", "6M", "1Y", "ALL"],
            value="6M",
            key="norm_window",
        )

    fig_norm = build_normalized_performance_figure(ohlcv_df, norm_syms, window=norm_window)
    st.plotly_chart(fig_norm, width="stretch")


def render_swing_tab(
    paper_plan: dict[str, Any] | None,
    rule_comp: dict[str, Any] | None,
) -> None:
    st.markdown('<div class="sr-section-title">스윙 dry-run 계획 현황 (paper_plan_swing_latest.json)</div>', unsafe_allow_html=True)
    if not paper_plan:
        st.info("`data/processed/paper_plan_swing_latest.json` 파일이 없습니다. (`paper_sim.py` dry-run 실행 후 생성)")
    else:
        evaluations = paper_plan.get("evaluations", []) or []
        counts = {d: 0 for d in DECISION_ORDER}
        for row in evaluations:
            if not isinstance(row, dict):
                continue
            dec = str(row.get("decision", "")).upper()
            counts[dec] = counts.get(dec, 0) + 1

        render_decision_badges(counts)

        meta_parts = []
        if paper_plan.get("plan_date"):
            meta_parts.append(f"계획일: {paper_plan['plan_date']}")
        limits = paper_plan.get("limits") or {}
        if "max_orders_per_day" in limits:
            meta_parts.append(f"일일 주문 상한: {limits['max_orders_per_day']}건")
        meta_parts.append(f"실제 제출 주문: {paper_plan.get('orders_submitted', 0)}건 (dry-run)")
        st.caption(" · ".join(meta_parts))

        if evaluations:
            eval_df = pd.DataFrame(evaluations)
            wanted_cols = [
                c
                for c in ("symbol", "decision", "close", "drawdown_52w_pct", "history_ok", "notional_usd", "reason")
                if c in eval_df.columns
            ]
            st.dataframe(
                eval_df[wanted_cols],
                width="stretch",
                hide_index=True,
                column_config={
                    "symbol": st.column_config.TextColumn("종목"),
                    "decision": st.column_config.TextColumn("판정"),
                    "close": st.column_config.NumberColumn("종가 ($)", format="$%.2f"),
                    "drawdown_52w_pct": st.column_config.NumberColumn("52주 낙폭", format="%.2f%%"),
                    "history_ok": st.column_config.CheckboxColumn("히스토리 정상"),
                    "notional_usd": st.column_config.NumberColumn("계획 금액 ($)", format="$%.2f"),
                    "reason": st.column_config.TextColumn("사유"),
                },
            )

    st.markdown('<div class="sr-section-title">규칙 프리셋 비교 (conservative / baseline / active)</div>', unsafe_allow_html=True)
    if not rule_comp:
        st.info("`data/processed/rule_comparison_latest.json` 파일이 없습니다. (`src/compare_rules.py` 실행 후 생성)")
    else:
        presets = rule_comp.get("presets", []) or []
        if presets:
            preset_rows = []
            for p in presets:
                if not isinstance(p, dict):
                    continue
                preset_rows.append(
                    {
                        "프리셋": f"{p.get('label_ko', '')} ({p.get('preset', '')})".strip(),
                        "52주 낙폭 기준 (%)": p.get("max_drawdown_52w_pct"),
                        "일일 상한": p.get("max_orders_per_day"),
                        "조건 충족": p.get("eligible_count"),
                        "PLAN_BUY": p.get("plan_buy_count"),
                        "CAPPED": p.get("capped_count"),
                        "BLOCKED": p.get("blocked_count"),
                        "SKIP": p.get("skip_count"),
                        "매수 계획 종목": ", ".join(p.get("plan_buy_symbols", []) or []) or "-",
                    }
                )
            st.dataframe(pd.DataFrame(preset_rows), width="stretch", hide_index=True)

        matrix = rule_comp.get("symbol_matrix", []) or []
        if matrix:
            mat_df = pd.DataFrame(matrix)
            ordered = [
                c
                for c in (
                    "symbol",
                    "close",
                    "drawdown_52w_pct",
                    "history_status",
                    "conservative_decision",
                    "baseline_decision",
                    "active_decision",
                )
                if c in mat_df.columns
            ]
            st.dataframe(
                mat_df[ordered],
                width="stretch",
                hide_index=True,
                column_config={
                    "symbol": st.column_config.TextColumn("종목"),
                    "close": st.column_config.NumberColumn("종가 ($)", format="$%.2f"),
                    "drawdown_52w_pct": st.column_config.NumberColumn("52주 낙폭", format="%.2f%%"),
                    "history_status": st.column_config.TextColumn("히스토리"),
                    "conservative_decision": st.column_config.TextColumn("conservative"),
                    "baseline_decision": st.column_config.TextColumn("baseline"),
                    "active_decision": st.column_config.TextColumn("active"),
                },
            )


def render_filings_and_brief_tab(
    filings_df: pd.DataFrame | None,
    umbrella_map: dict[str, bool],
    brief_md: str | None,
) -> None:
    st.markdown('<div class="sr-section-title">운영 기업 및 실물 신탁(GLD) SEC 공시</div>', unsafe_allow_html=True)
    if filings_df is None or filings_df.empty:
        st.info("`data/processed/filings_latest.csv` 파일이 없습니다. (`src/fetch_filings.py` 실행 후 생성)")
    else:
        df = filings_df.copy()
        df["symbol"] = df["symbol"].astype(str).str.strip().str.upper() if "symbol" in df.columns else ""
        df["entity_type"] = (
            df["entity_type"].astype(str).str.strip().str.lower() if "entity_type" in df.columns else ""
        )

        def _is_umbrella(row: pd.Series) -> bool:
            sym = row.get("symbol", "")
            if sym in umbrella_map:
                return umbrella_map[sym]
            return row.get("entity_type", "") in {"etf", "umbrella_trust"}

        mask = df.apply(_is_umbrella, axis=1)
        operating_df = df[~mask].copy()
        umbrella_df = df[mask].copy()

        if operating_df.empty:
            st.info("표시할 개별주/GLD 공시 내역이 없습니다.")
        else:
            if "filing_date" in operating_df.columns:
                operating_df = operating_df.sort_values(
                    by=["filing_date", "symbol"], ascending=[False, True], na_position="last"
                )
            display_cols = [
                c
                for c in ("symbol", "entity_type", "form", "filing_date", "report_date", "items", "sec_url")
                if c in operating_df.columns
            ]
            st.dataframe(
                operating_df[display_cols],
                width="stretch",
                hide_index=True,
                column_config={
                    "symbol": st.column_config.TextColumn("종목"),
                    "entity_type": st.column_config.TextColumn("유형"),
                    "form": st.column_config.TextColumn("서식"),
                    "filing_date": st.column_config.TextColumn("제출일"),
                    "report_date": st.column_config.TextColumn("보고 기준일"),
                    "items": st.column_config.TextColumn("항목"),
                    "sec_url": st.column_config.LinkColumn("SEC 원문", display_text="원문 열기"),
                },
            )

        if not umbrella_df.empty:
            counts_by_sym = umbrella_df.groupby("symbol").size().sort_index()
            summary_str = ", ".join(f"{sym} {cnt}건" for sym, cnt in counts_by_sym.items())
            st.caption(f"Umbrella-trust ETF 공시 요약: 총 **{len(umbrella_df)}건** ({summary_str})")

    st.markdown('<div class="sr-section-title">모닝 브리핑 (morning_brief_latest.md)</div>', unsafe_allow_html=True)
    if brief_md and brief_md.strip():
        with st.container(border=True):
            st.markdown(brief_md)
    else:
        st.info("`data/processed/morning_brief_latest.md` 파일이 없습니다. (`src/daily_brief.py` 실행 후 생성)")


def build_freshness_text(
    snapshot_meta: dict[str, Any] | None,
    ohlcv_df: pd.DataFrame,
    last_run: dict[str, Any] | None,
    unique_total: int,
    is_cloud_mode: bool,
) -> str:
    """헤더용 데이터 신선도 안내 문구를 생성합니다."""
    parts: list[str] = []

    as_of = str((snapshot_meta or {}).get("as_of_date") or "").strip()
    if not as_of and not ohlcv_df.empty and "date" in ohlcv_df.columns:
        max_dt = ohlcv_df["date"].max()
        if pd.notna(max_dt):
            as_of = max_dt.strftime("%Y-%m-%d")
    if as_of:
        parts.append(f"기준일 {as_of}")

    updated_kst = str((snapshot_meta or {}).get("generated_at_kst") or "").strip()
    if not updated_kst and last_run and last_run.get("finished_at_utc"):
        raw_ts = str(last_run["finished_at_utc"]).strip().replace("Z", "+00:00")
        try:
            dt_utc = datetime.fromisoformat(raw_ts)
            if dt_utc.tzinfo is None:
                dt_utc = dt_utc.replace(tzinfo=timezone.utc)
            updated_kst = dt_utc.astimezone(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M KST")
        except ValueError:
            updated_kst = str(last_run["finished_at_utc"])[:16].replace("T", " ") + " UTC"
    if updated_kst:
        parts.append(f"갱신 {updated_kst}")

    t_count = (snapshot_meta or {}).get("ticker_count")
    try:
        t_count_int = int(t_count) if t_count is not None else unique_total
    except (TypeError, ValueError):
        t_count_int = unique_total
    if t_count_int > 0:
        parts.append(f"{t_count_int}종목")

    src_raw = str((snapshot_meta or {}).get("source") or "").strip().lower()
    if is_cloud_mode:
        if src_raw == "github-actions":
            parts.append("스냅샷 모드 (GitHub Actions)")
        elif src_raw == "local-windows":
            parts.append("스냅샷 모드 (Local Windows)")
        else:
            parts.append("스냅샷 모드")
    else:
        parts.append("로컬 DB 모드")

    return " · ".join(parts)


# ---------------------------------------------------------------------------
# 메인 엔트리
# ---------------------------------------------------------------------------
def main() -> None:
    st.set_page_config(
        page_title="stock-radar 리서치 대시보드 v2.3",
        page_icon="📊",
        layout="wide",
    )
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

    # 데이터 로드 (data/processed/ 및 market.db 우선, 없으면 data/cloud/ 스냅샷 폴백)
    last_run_path, last_run_src = resolve_data_file("last_run_status.json")
    ind_path, ind_src = resolve_data_file("indicators_latest.csv")
    plan_path, plan_src = resolve_data_file("paper_plan_swing_latest.json")
    rule_path, rule_src = resolve_data_file("rule_comparison_latest.json")
    filings_path, filings_src = resolve_data_file("filings_latest.csv")
    brief_path, brief_src = resolve_data_file("morning_brief_latest.md")
    meta_path, _meta_src = resolve_data_file("snapshot_meta.json")

    snapshot_meta = load_json_safe(meta_path) if meta_path else None
    last_run = load_json_safe(last_run_path) if last_run_path else None
    core_list = load_watchlist(CORE_TICKERS_PATH)
    swing_list = load_watchlist(SWING_TICKERS_PATH)
    core_symbols = [item["symbol"] for item in core_list]
    swing_symbols = [item["symbol"] for item in swing_list]
    all_symbols = list(dict.fromkeys(core_symbols + swing_symbols))
    role_map = {item["symbol"]: item["role"] for item in core_list + swing_list}

    paper_plan = load_json_safe(plan_path) if plan_path else None
    rule_comp = load_json_safe(rule_path) if rule_path else None
    raw_indicators = load_csv_safe(ind_path) if ind_path else None
    indicators_df = enrich_indicators(raw_indicators, core_list, swing_list, paper_plan)
    ohlcv_df, bars_src = load_ohlcv_with_fallback()
    filings_df = load_csv_safe(filings_path) if filings_path else None
    umbrella_map = load_umbrella_map()
    brief_md = load_text_safe(brief_path) if brief_path else None

    is_cloud_mode = (bars_src == "cloud") or any(
        s == "cloud" for s in (last_run_src, ind_src, plan_src, rule_src, filings_src, brief_src)
    )
    if is_cloud_mode:
        mode_badge = '<span class="sr-mode-pill sr-mode-cloud">스냅샷 모드</span>'
        subtitle = "클라우드 읽기 전용 스냅샷(data/cloud/) · 외부 API 호출 0회 · API 키 불필요 · 실제/모의 주문 0건"
    else:
        mode_badge = '<span class="sr-mode-pill sr-mode-local">로컬 DB 모드</span>'
        subtitle = "로컬 수집 산출물 조회 전용 · 외부 API 호출 0회 · API 키 불필요 · 실제/모의 주문 0건"

    unique_total_hdr = len(all_symbols) if all_symbols else (int(indicators_df["symbol"].nunique()) if not indicators_df.empty else 0)
    freshness_text = html.escape(
        build_freshness_text(snapshot_meta, ohlcv_df, last_run, unique_total_hdr, is_cloud_mode)
    )

    # 헤더 스트립 (단일 라인 HTML — 들여쓰기 코드블록 방지)
    hdr_l, hdr_r = st.columns([7, 1])
    with hdr_l:
        st.markdown(
            f'<div class="sr-header">'
            f'<div class="sr-kicker">STOCK-RADAR · RESEARCH MONITOR · READ-ONLY</div>'
            f'<div class="sr-title">stock-radar 리서치 대시보드 v2.3{mode_badge}</div>'
            f'<p class="sr-subtitle">{subtitle}</p>'
            f'<div class="sr-freshness">{freshness_text}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
    with hdr_r:
        st.write("")
        st.write("")
        if st.button("새로고침", width="stretch"):
            st.rerun()

    unique_total = len(all_symbols) if all_symbols else (int(indicators_df["symbol"].nunique()) if not indicators_df.empty else 0)
    last_status_label = format_status_label(last_run.get("overall_status") if last_run else None)
    last_finished = str((last_run or {}).get("finished_at_utc") or "")[:19].replace("T", " ")
    planned_count = len((paper_plan or {}).get("planned_orders", []) or []) if paper_plan else None
    planned_text = f"{planned_count}건" if planned_count is not None else "미생성"
    plan_date = str((paper_plan or {}).get("plan_date") or "")

    render_kpi_strip(
        last_status_label=last_status_label,
        last_finished=last_finished,
        unique_total=unique_total,
        core_count=len(core_symbols),
        swing_count=len(swing_symbols),
        planned_text=planned_text,
        plan_date=plan_date,
    )

    tab_summary, tab_tech, tab_div, tab_swing, tab_sec = st.tabs(
        [
            f"리서치 요약 ({unique_total}종목)",
            "기술적 차트 분석",
            "분산·상대성과",
            "스윙 실험 & 규칙 비교",
            "SEC 공시 & 브리핑",
        ]
    )

    with tab_summary:
        render_summary_tab(indicators_df, core_symbols, swing_symbols)

    with tab_tech:
        render_technical_tab(ohlcv_df, all_symbols, role_map, indicators_df)

    with tab_div:
        render_diversification_tab(ohlcv_df, core_symbols, swing_symbols, all_symbols)

    with tab_swing:
        render_swing_tab(paper_plan, rule_comp)

    with tab_sec:
        render_filings_and_brief_tab(filings_df, umbrella_map, brief_md)

    st.markdown(
        '<div class="sr-footer">※ 본 대시보드는 교육·검증용 로컬 모니터링 도구이며 투자 자문이나 매매 권유가 아닙니다.</div>',
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
