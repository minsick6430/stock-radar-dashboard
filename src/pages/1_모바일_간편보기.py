"""Stock Radar v3.4 — 모바일 간편보기 (에디토리얼 마스트헤드, ~390px 최적화)."""

from __future__ import annotations

import html
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

_SRC_DIR = str(Path(__file__).resolve().parent.parent)
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from dashboard import (  # noqa: E402
    BG_CANVAS_BOT,
    BG_CANVAS_TOP,
    BG_CARD,
    BORDER_HAIRLINE,
    BRONZE_AMBER,
    DECISION_BG,
    DECISION_COLORS,
    DECISION_KO,
    ENTITY_KO,
    FOREST_GREEN,
    INK_CHARCOAL,
    TEXT_MUTED,
    RADAR_SVG_ICON,
    build_smart_brief_lines,
    build_status_pills_html,
    format_price,
    get_core_top5_drawdown,
    ko_span,
    load_all_bundle,
)

MOBILE_CSS = f"""
<style>
.stApp {{ background: linear-gradient(180deg, {BG_CANVAS_TOP} 0%, {BG_CANVAS_BOT} 100%); color: {INK_CHARCOAL}; }}
.block-container {{ padding: 3.2rem 0.95rem 2.2rem 0.95rem; max-width: 460px; }}
.mb-title {{ font-size: 1.32rem; font-weight: 800; color: {INK_CHARCOAL}; margin: 0 0 2px 0; font-family: Georgia, "Noto Serif KR", serif; }}
.mb-meta {{ font-size: 0.76rem; color: {TEXT_MUTED}; font-weight: 500; font-variant-numeric: tabular-nums; margin-bottom: 6px; }}
.mb-card {{ background: {BG_CARD}; border: 1px solid {BORDER_HAIRLINE}; border-radius: 14px; box-shadow: 0 4px 16px rgba(31, 36, 33, 0.05); padding: 16px 17px 18px 17px; margin-bottom: 13px; }}
.mb-card-title {{ font-size: 1.07rem; font-weight: 700; color: {INK_CHARCOAL}; margin: 0 0 10px 0; }}
.mb-brief-row {{ display: flex; align-items: flex-start; gap: 10px; padding: 7px 0; border-bottom: 1px solid #EFEAE0; font-size: 0.96rem; line-height: 1.58; color: {INK_CHARCOAL}; }}
.mb-brief-row:last-child {{ border-bottom: none; padding-bottom: 2px; }}
.mb-dot {{ flex: 0 0 auto; width: 22px; height: 22px; border-radius: 999px; background: #F5ECDC; color: {BRONZE_AMBER}; border: 1px solid #E8D8BC; font-size: 0.70rem; font-weight: 800; display: inline-flex; align-items: center; justify-content: center; margin-top: 1px; font-variant-numeric: tabular-nums; }}
.mb-bar-row {{ margin-bottom: 10px; }}
.mb-bar-top {{ display: flex; justify-content: space-between; font-size: 0.95rem; font-weight: 600; color: {INK_CHARCOAL}; margin-bottom: 5px; font-variant-numeric: tabular-nums; }}
.mb-bar-track {{ background: #ECE6DA; border-radius: 999px; height: 8px; width: 100%; overflow: hidden; }}
.mb-bar-fill {{ background: {INK_CHARCOAL}; height: 8px; border-radius: 999px; }}
.mb-bar-fill-top {{ background: {FOREST_GREEN}; height: 8px; border-radius: 999px; }}
.mb-item {{ display: flex; justify-content: space-between; align-items: center; padding: 9px 0; border-bottom: 1px solid #EFEAE0; font-size: 0.95rem; font-variant-numeric: tabular-nums; }}
.mb-item:last-child {{ border-bottom: none; padding-bottom: 2px; }}
.mb-pill {{ padding: 2px 8px; border-radius: 999px; font-size: 0.74rem; font-weight: 700; white-space: nowrap; }}
.mb-link, .mb-link:link, .mb-link:visited {{ color: {FOREST_GREEN} !important; text-decoration: none !important; font-weight: 700; font-size: 0.90rem; white-space: nowrap; }}
.mb-link:hover {{ color: #1E4E33 !important; text-decoration: underline !important; }}
.mb-empty {{ font-size: 0.84rem; color: {TEXT_MUTED}; }}
.mb-footer {{ margin-top: 14px; font-size: 0.74rem; color: {TEXT_MUTED}; text-align: center; }}
.mb-masthead {{ display: flex; align-items: center; gap: 9px; }}
.mb-radar-icon {{ flex: 0 0 auto; display: inline-flex; align-items: center; justify-content: center; width: 32px; height: 32px; border-radius: 9px; background: #E9F2EC; border: 1px solid #CBE0D2; }}
.mb-eyebrow {{ font-size: 10px; font-weight: 700; letter-spacing: 0.13em; color: #9A7B56; text-transform: uppercase; line-height: 1.1; margin-bottom: 1px; }}
.sr-status-pills {{ display: flex; flex-wrap: wrap; align-items: center; gap: 5px; margin: 8px 0 12px 0; }}
.sr-meta-pill {{ display: inline-flex; align-items: center; gap: 4px; padding: 3px 9px; border-radius: 999px; font-size: 12px; font-weight: 600; background: #EFEAE0; border: 1px solid #E2DBD0; color: #4A463F; white-space: nowrap; font-variant-numeric: tabular-nums; }}
.sr-meta-pill-ok {{ background: #E6F0EA; border-color: #C7DFD0; color: #23533A; }}
.sr-meta-pill-warn {{ background: #F5ECDC; border-color: #E7D5B4; color: #8C5E26; }}
.sr-meta-pill-err {{ background: #F4E4E2; border-color: #E5C7C3; color: #8C3B32; }}
.sr-status-dot {{ width: 6px; height: 6px; border-radius: 999px; background: currentColor; display: inline-block; }}
div.st-key-v34_mob_currency div[role="radiogroup"] {{ display: inline-flex !important; flex-direction: row !important; gap: 2px !important; background: #EAE3D7; border: 1px solid #DDD4C5; border-radius: 999px; padding: 3px; width: fit-content; float: right; }}
div.st-key-v34_mob_currency div[role="radiogroup"] > label {{ margin: 0 !important; padding: 4px 12px !important; border-radius: 999px !important; cursor: pointer; font-size: 12.5px !important; font-weight: 700 !important; color: #5F5B53 !important; background: transparent !important; }}
div.st-key-v34_mob_currency div[role="radiogroup"] > label > div:first-child {{ display: none !important; }}
div.st-key-v34_mob_currency div[role="radiogroup"] > label[data-checked="true"], div.st-key-v34_mob_currency div[role="radiogroup"] > label:has(input:checked) {{ background: #2C6E49 !important; color: #FFFDF9 !important; }}
div.st-key-v34_mob_currency div[role="radiogroup"] > label[data-checked="true"] p, div.st-key-v34_mob_currency div[role="radiogroup"] > label:has(input:checked) p {{ color: #FFFDF9 !important; font-weight: 700 !important; }}
</style>
"""


def build_mobile_top5_html(top5_df: pd.DataFrame, currency: str, usd_krw: float | None) -> str:
    if top5_df.empty:
        return '<div class="mb-empty">표시할 낙폭 자료가 없습니다.</div>'
    max_abs = max(abs(float(top5_df["drawdown_52w_pct"].min())), 1.0)
    rows_html = []
    for idx, (_, row) in enumerate(top5_df.iterrows()):
        dd = float(row["drawdown_52w_pct"])
        pct_width = min(100.0, max(6.0, (abs(dd) / max_abs) * 100.0))
        p_txt = format_price(row.get("close"), currency, usd_krw)
        fill_cls = "mb-bar-fill-top" if idx == 0 else "mb-bar-fill"
        rows_html.append(
            f'<div class="mb-bar-row">'
            f'<div class="mb-bar-top"><span>{ko_span(row["symbol"], bold=True)} <span style="color:{TEXT_MUTED};font-weight:500;">{html.escape(p_txt)}</span></span><span>{dd:.1f}%</span></div>'
            f'<div class="mb-bar-track"><div class="{fill_cls}" style="width:{pct_width:.1f}%;"></div></div>'
            f'</div>'
        )
    return "".join(rows_html)


def build_mobile_swing_html(paper_plan: dict | None, currency: str, usd_krw: float | None) -> str:
    if not paper_plan:
        return '<div class="mb-empty">스윙 점검 자료가 없습니다.</div>'
    picked = []
    for row in paper_plan.get("evaluations", []) or []:
        if not isinstance(row, dict):
            continue
        code = str(row.get("decision", "")).upper()
        if code in {"PLAN_BUY", "CAPPED"}:
            picked.append((row, DECISION_KO[code]))
    if not picked:
        return '<div class="mb-empty">현재 매수 검토·한도 보류 종목이 없습니다.</div>'
    items = []
    for row, label in picked:
        p_txt = format_price(row.get("close"), currency, usd_krw)
        dd = row.get("drawdown_52w_pct")
        dd_txt = f"{float(dd):.1f}%" if dd is not None and pd.notna(dd) else "-"
        fg = DECISION_COLORS[label]
        bg = DECISION_BG[label]
        items.append(
            f'<div class="mb-item">'
            f'<div><div>{ko_span(row.get("symbol", ""), bold=True)}</div>'
            f'<div style="color:{TEXT_MUTED};font-size:0.77rem;">{html.escape(p_txt)} · 52주 {dd_txt}</div></div>'
            f'<span class="mb-pill" style="color:{fg};background:{bg};">{label}</span>'
            f'</div>'
        )
    return "".join(items)


def build_mobile_filings_html(filings_df: pd.DataFrame | None, umbrella_map: dict[str, bool], limit: int = 5) -> str:
    if filings_df is None or filings_df.empty:
        return '<div class="mb-empty">표시할 주요 공시가 없습니다.</div>'
    df = filings_df.copy()
    df["symbol"] = df["symbol"].astype(str).str.strip().str.upper() if "symbol" in df.columns else ""
    df["entity_type"] = df["entity_type"].astype(str).str.strip().str.lower() if "entity_type" in df.columns else ""
    is_umb = df.apply(lambda r: umbrella_map[r["symbol"]] if r["symbol"] in umbrella_map else (r["entity_type"] in {"etf", "umbrella_trust"}), axis=1)
    op = df[~is_umb].copy()
    if op.empty:
        return '<div class="mb-empty">개별 기업·실물 신탁 공시가 없습니다.</div>'
    if "filing_date" in op.columns:
        op = op.sort_values(["filing_date", "symbol"], ascending=[False, True], na_position="last")
    items = []
    for _, row in op.head(limit).iterrows():
        form = html.escape(str(row.get("form", "")))
        fdate = html.escape(str(row.get("filing_date", "")))
        kind = html.escape(ENTITY_KO.get(str(row.get("entity_type", "")), "기업"))
        url = str(row.get("sec_url", "") or "").strip()
        link_html = f'<a class="mb-link" href="{html.escape(url)}" target="_blank" rel="noopener">열기</a>' if url.startswith("http") else ""
        items.append(
            f'<div class="mb-item">'
            f'<span>{ko_span(row.get("symbol", ""), bold=True)} · {form} <span style="color:{TEXT_MUTED};font-size:0.76rem;">({kind}, {fdate})</span></span>'
            f'{link_html}'
            f'</div>'
        )
    return "".join(items)


def main() -> None:
    st.set_page_config(page_title="Stock Radar 모바일", page_icon="📱", layout="centered")
    st.markdown(MOBILE_CSS, unsafe_allow_html=True)

    bundle = load_all_bundle()

    hdr_l, hdr_r = st.columns([3, 1.9], vertical_alignment="center")
    with hdr_l:
        st.markdown(
            f'<div class="mb-masthead"><span class="mb-radar-icon">{RADAR_SVG_ICON}</span>'
            f'<div><div class="mb-eyebrow">EDITORIAL RESEARCH</div><div class="mb-title">Stock Radar</div></div></div>',
            unsafe_allow_html=True,
        )
    with hdr_r:
        currency = st.radio("통화", ["KRW", "USD"], index=0, horizontal=True, label_visibility="collapsed", key="v34_mob_currency")

    if currency == "KRW" and not bundle.get("usd_krw"):
        currency = "USD"
    st.markdown(build_status_pills_html(bundle), unsafe_allow_html=True)

    smart_lines = build_smart_brief_lines(bundle)
    brief_rows = "".join(
        f'<div class="mb-brief-row"><span class="mb-dot">{idx:02d}</span><span>{line}</span></div>'
        for idx, line in enumerate(smart_lines, 1)
    )
    st.markdown(f'<div class="mb-card"><div class="mb-card-title">오늘의 브리핑</div>{brief_rows}</div>', unsafe_allow_html=True)

    top5 = get_core_top5_drawdown(bundle["indicators_df"], bundle["core_symbols"])
    st.markdown(
        f'<div class="mb-card"><div class="mb-card-title">장기 코어 낙폭 TOP 5</div>{build_mobile_top5_html(top5, currency, bundle.get("usd_krw"))}</div>',
        unsafe_allow_html=True,
    )

    st.markdown(
        f'<div class="mb-card"><div class="mb-card-title">스윙 매수 검토</div>{build_mobile_swing_html(bundle["paper_plan"], currency, bundle.get("usd_krw"))}</div>',
        unsafe_allow_html=True,
    )

    st.markdown(
        f'<div class="mb-card"><div class="mb-card-title">주요 공시</div>{build_mobile_filings_html(bundle["filings_df"], bundle["umbrella_map"], limit=5)}</div>',
        unsafe_allow_html=True,
    )

    st.markdown('<div class="mb-footer">교육·검증용 모니터링 도구이며 투자 자문이나 매매 권유가 아닙니다.</div>', unsafe_allow_html=True)


if __name__ == "__main__":
    main()
