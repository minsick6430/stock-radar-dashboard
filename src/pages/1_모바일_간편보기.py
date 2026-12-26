"""Stock Radar v3 — 모바일 간편보기 페이지 (~390px 화면 최적화).

- 무거운 차트/가로 스크롤 테이블 없음
- 세로 카드형 구성:
  1) 오늘의 브리핑 (3줄 요약)
  2) 장기 코어 낙폭 TOP 5 (모바일 가로 막대)
  3) 스윙 매수 검토 (매수 검토 / 한도 보류 종목만)
  4) 주요 공시 (최근 5건 원문 링크)
"""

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
    BG_CARD,
    BG_PAGE,
    BORDER_HAIRLINE,
    DECISION_BG,
    DECISION_COLORS,
    DECISION_KO,
    ENTITY_KO,
    NAVY_PRIMARY,
    TEAL_SWING,
    TEXT_MUTED,
    TEXT_PRIMARY,
    build_smart_brief_lines,
    build_status_strip,
    get_core_top5_drawdown,
    load_all_bundle,
)

MOBILE_CSS = f"""
<style>
.stApp {{ background: linear-gradient(180deg, #E8EEF6 0%, #F2F5FA 38%, #EEF2F7 100%); color: {TEXT_PRIMARY}; }}
.block-container {{ padding: 3.2rem 0.95rem 2.2rem 0.95rem; max-width: 460px; }}
.mb-hdr {{ background: {BG_CARD}; border: 1px solid #D7E0EC; border-top: 4px solid {NAVY_PRIMARY}; border-radius: 14px; box-shadow: 0 6px 20px rgba(15, 39, 68, 0.06); padding: 13px 16px; margin-bottom: 14px; }}
.mb-title-row {{ display: flex; align-items: center; gap: 8px; margin-bottom: 4px; }}
.mb-dot {{ width: 8px; height: 8px; border-radius: 999px; background: {NAVY_PRIMARY}; display: inline-block; }}
.mb-title {{ font-size: 1.24rem; font-weight: 800; color: {NAVY_PRIMARY}; margin: 0; }}
.mb-meta {{ font-size: 0.77rem; color: {TEXT_MUTED}; font-weight: 600; font-variant-numeric: tabular-nums; }}
.mb-card {{ background: {BG_CARD}; border: 1px solid #D7E0EC; border-radius: 14px; box-shadow: 0 6px 20px rgba(15, 39, 68, 0.06); padding: 15px 16px; margin-bottom: 13px; }}
.mb-card-title {{ font-size: 0.96rem; font-weight: 700; color: {NAVY_PRIMARY}; margin: 0 0 10px 0; }}
.mb-brief {{ margin: 0; padding-left: 16px; font-size: 0.88rem; line-height: 1.62; color: {TEXT_PRIMARY}; }}
.mb-brief li {{ margin-bottom: 6px; }}
.mb-brief li:last-child {{ margin-bottom: 0; }}
.mb-bar-row {{ margin-bottom: 10px; }}
.mb-bar-top {{ display: flex; justify-content: space-between; font-size: 0.86rem; font-weight: 600; color: {TEXT_PRIMARY}; margin-bottom: 4px; font-variant-numeric: tabular-nums; }}
.mb-bar-track {{ background: #EDF1F7; border-radius: 999px; height: 9px; width: 100%; overflow: hidden; }}
.mb-bar-fill {{ background: {NAVY_PRIMARY}; height: 9px; border-radius: 999px; }}
.mb-item {{ display: flex; justify-content: space-between; align-items: center; padding: 8px 0; border-bottom: 1px solid #EEF2F6; font-size: 0.88rem; font-variant-numeric: tabular-nums; }}
.mb-item:last-child {{ border-bottom: none; padding-bottom: 2px; }}
.mb-pill {{ padding: 2px 8px; border-radius: 999px; font-size: 0.74rem; font-weight: 700; }}
.mb-link {{ color: {TEAL_SWING}; text-decoration: none; font-weight: 600; font-size: 0.82rem; }}
.mb-empty {{ font-size: 0.84rem; color: {TEXT_MUTED}; }}
.mb-footer {{ margin-top: 16px; font-size: 0.74rem; color: {TEXT_MUTED}; text-align: center; }}
</style>
"""


def build_mobile_top5_html(top5_df: pd.DataFrame) -> str:
    if top5_df.empty:
        return '<div class="mb-empty">표시할 낙폭 자료가 없습니다.</div>'
    max_abs = max(abs(float(top5_df["drawdown_52w_pct"].min())), 1.0)
    rows_html = []
    for _, row in top5_df.iterrows():
        sym = html.escape(str(row["symbol"]))
        dd = float(row["drawdown_52w_pct"])
        pct_width = min(100.0, max(6.0, (abs(dd) / max_abs) * 100.0))
        close_txt = f"${float(row['close']):,.2f}" if pd.notna(row.get("close")) else ""
        rows_html.append(
            f'<div class="mb-bar-row">'
            f'<div class="mb-bar-top"><span>{sym} {html.escape(close_txt)}</span><span>{dd:.1f}%</span></div>'
            f'<div class="mb-bar-track"><div class="mb-bar-fill" style="width:{pct_width:.1f}%;"></div></div>'
            f'</div>'
        )
    return "".join(rows_html)


def build_mobile_swing_html(paper_plan: dict | None) -> str:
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
        sym = html.escape(str(row.get("symbol", "")))
        dd = row.get("drawdown_52w_pct")
        dd_txt = f"{float(dd):.1f}%" if dd is not None and pd.notna(dd) else "-"
        fg = DECISION_COLORS[label]
        bg = DECISION_BG[label]
        items.append(
            f'<div class="mb-item">'
            f'<span><b>{sym}</b> · {dd_txt}</span>'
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
        sym = html.escape(str(row.get("symbol", "")))
        form = html.escape(str(row.get("form", "")))
        fdate = html.escape(str(row.get("filing_date", "")))
        kind = html.escape(ENTITY_KO.get(str(row.get("entity_type", "")), "기업"))
        url = str(row.get("sec_url", "") or "").strip()
        link_html = f'<a class="mb-link" href="{html.escape(url)}" target="_blank" rel="noopener">열기</a>' if url.startswith("http") else ""
        items.append(
            f'<div class="mb-item">'
            f'<span><b>{sym}</b> · {form} <span style="color:{TEXT_MUTED};font-size:0.78rem;">({kind}, {fdate})</span></span>'
            f'{link_html}'
            f'</div>'
        )
    return "".join(items)


def main() -> None:
    st.set_page_config(page_title="Stock Radar 모바일", page_icon="📱", layout="centered")
    st.markdown(MOBILE_CSS, unsafe_allow_html=True)

    bundle = load_all_bundle()
    status_line = html.escape(build_status_strip(bundle))

    st.markdown(
        f'<div class="mb-hdr"><div class="mb-title-row"><span class="mb-dot"></span><div class="mb-title">Stock Radar</div></div><div class="mb-meta">{status_line}</div></div>',
        unsafe_allow_html=True,
    )

    # 1. 오늘의 브리핑 (스마트 3줄 요약)
    smart_lines = build_smart_brief_lines(bundle)
    brief_html = '<ul class="mb-brief">' + "".join(f"<li>{line}</li>" for line in smart_lines) + "</ul>"
    st.markdown(f'<div class="mb-card"><div class="mb-card-title">오늘의 브리핑</div>{brief_html}</div>', unsafe_allow_html=True)

    # 2. 장기 코어 낙폭 TOP 5
    top5 = get_core_top5_drawdown(bundle["indicators_df"], bundle["core_symbols"])
    st.markdown(
        f'<div class="mb-card"><div class="mb-card-title">장기 코어 낙폭 TOP 5</div>{build_mobile_top5_html(top5)}</div>',
        unsafe_allow_html=True,
    )

    # 3. 스윙 매수 검토
    st.markdown(
        f'<div class="mb-card"><div class="mb-card-title">스윙 매수 검토</div>{build_mobile_swing_html(bundle["paper_plan"])}</div>',
        unsafe_allow_html=True,
    )

    # 4. 주요 공시
    st.markdown(
        f'<div class="mb-card"><div class="mb-card-title">주요 공시</div>{build_mobile_filings_html(bundle["filings_df"], bundle["umbrella_map"], limit=5)}</div>',
        unsafe_allow_html=True,
    )

    st.markdown(
        '<div class="mb-footer">교육·검증용 모니터링 도구이며 투자 자문이나 매매 권유가 아닙니다.</div>',
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
