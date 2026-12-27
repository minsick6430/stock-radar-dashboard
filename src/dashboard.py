"""Stock Radar v4.1 — 민식이의 100 Swing-First Edition (PC 메인 앱).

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

import numpy as np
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

# 111종목 한국어 표시명 매핑 (메인 화면은 민식이의 100 스윙 전용)
# 111종목 한국어 표시명 (장기 코어 11 + 민식이의 100 스윙, 호버 시 영문 티커 표시)
TICKER_NAMES_KO: dict[str, str] = {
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
    "MSFT": "마이크로소프트",
    "AMZN": "아마존",
    "AAPL": "애플",
    "GOOGL": "알파벳 A",
    "META": "메타",
    "ORCL": "오라클",
    "CRM": "세일즈포스",
    "NOW": "서비스나우",
    "ADBE": "어도비",
    "INTU": "인튜이트",
    "PANW": "팔로알토 네트웍스",
    "CRWD": "크라우드스트라이크",
    "SNPS": "시높시스",
    "CDNS": "케이던스 디자인",
    "WDAY": "워크데이",
    "PLTR": "팔란티어",
    "AMD": "AMD",
    "AVGO": "브로드컴",
    "QCOM": "퀄컴",
    "TXN": "텍사스 인스트루먼트",
    "MU": "마이크론",
    "BRK.B": "버크셔 해서웨이 B",
    "V": "비자",
    "MA": "마스터카드",
    "AXP": "아메리칸 익스프레스",
    "GS": "골드만삭스",
    "MS": "모건스탠리",
    "BLK": "블랙록",
    "SCHW": "찰스 슈왑",
    "SPGI": "S&P 글로벌",
    "MCO": "무디스",
    "ICE": "인터콘티넨탈 익스체인지",
    "CME": "CME 그룹",
    "CB": "처브",
    "PGR": "프로그레시브",
    "TRV": "트래블러스",
    "WMT": "월마트",
    "COST": "코스트코",
    "HD": "홈디포",
    "LOW": "로우스",
    "TGT": "타깃",
    "NKE": "나이키",
    "MCD": "맥도날드",
    "SBUX": "스타벅스",
    "CMG": "치폴레",
    "BKNG": "부킹 홀딩스",
    "TJX": "TJX 컴퍼니스",
    "PG": "프록터앤드갬블",
    "KO": "코카콜라",
    "PEP": "펩시코",
    "CAT": "캐터필러",
    "UNP": "유니온 퍼시픽",
    "FDX": "페덱스",
    "UPS": "UPS",
    "DE": "디어 앤 컴퍼니",
    "LMT": "록히드 마틴",
    "RTX": "RTX",
    "NOC": "노스롭 그루먼",
    "HON": "허니웰",
    "ETN": "이튼",
    "GE": "GE 에어로스페이스",
    "CSX": "CSX",
    "LLY": "일라이 릴리",
    "JNJ": "존슨앤드존슨",
    "UNH": "유나이티드헬스",
    "ABBV": "애브비",
    "MRK": "머크",
    "PFE": "화이자",
    "TMO": "써모피셔 사이언티픽",
    "ABT": "애보트",
    "ISRG": "인튜이티브 서지컬",
    "SYK": "스트라이커",
    "VRTX": "버텍스 파마",
    "REGN": "리제네론",
    "XOM": "엑슨모빌",
    "CVX": "셰브런",
    "COP": "코노코필립스",
    "SLB": "슐럼버거",
    "FCX": "프리포트 맥모란",
    "NEM": "뉴몬트",
    "LIN": "린데",
    "NEE": "넥스트에라 에너지",
    "SO": "서던 컴퍼니",
    "VST": "비스트라",
    "NFLX": "넷플릭스",
    "DIS": "디즈니",
    "TMUS": "T모바일",
    "VZ": "버라이즌",
    "T": "AT&T",
    "AMT": "아메리칸 타워",
    "PLD": "프롤로지스",
    "EQIX": "에퀴닉스",
    "O": "리얼티 인컴",
    "IWM": "러셀 2000 ETF",
    "TLT": "미국 20년+ 국채",
    "XLF": "금융 섹터 ETF",
    "XLI": "산업재 섹터 ETF",
    "XLE": "에너지 섹터 ETF",
    "XLV": "헬스케어 섹터 ETF",
    "HYG": "하이일드 회사채 ETF"
}

SECTOR_ORDER: list[str] = ["빅테크·소프트웨어", "금융·결제", "소비재·리테일", "물류·산업·방산", "헬스케어·바이오", "에너지·원자재·유틸", "통신·미디어", "리츠·인프라", "섹터·채권 ETF"]
SYMBOL_TO_SECTOR: dict[str, str] = {
    "MSFT": "빅테크·소프트웨어",
    "AMZN": "빅테크·소프트웨어",
    "AAPL": "빅테크·소프트웨어",
    "GOOGL": "빅테크·소프트웨어",
    "META": "빅테크·소프트웨어",
    "ORCL": "빅테크·소프트웨어",
    "CRM": "빅테크·소프트웨어",
    "NOW": "빅테크·소프트웨어",
    "ADBE": "빅테크·소프트웨어",
    "INTU": "빅테크·소프트웨어",
    "PANW": "빅테크·소프트웨어",
    "CRWD": "빅테크·소프트웨어",
    "SNPS": "빅테크·소프트웨어",
    "CDNS": "빅테크·소프트웨어",
    "WDAY": "빅테크·소프트웨어",
    "PLTR": "빅테크·소프트웨어",
    "AMD": "빅테크·소프트웨어",
    "AVGO": "빅테크·소프트웨어",
    "QCOM": "빅테크·소프트웨어",
    "TXN": "빅테크·소프트웨어",
    "MU": "빅테크·소프트웨어",
    "BRK.B": "금융·결제",
    "V": "금융·결제",
    "MA": "금융·결제",
    "AXP": "금융·결제",
    "GS": "금융·결제",
    "MS": "금융·결제",
    "BLK": "금융·결제",
    "SCHW": "금융·결제",
    "SPGI": "금융·결제",
    "MCO": "금융·결제",
    "ICE": "금융·결제",
    "CME": "금융·결제",
    "CB": "금융·결제",
    "PGR": "금융·결제",
    "TRV": "금융·결제",
    "WMT": "소비재·리테일",
    "COST": "소비재·리테일",
    "HD": "소비재·리테일",
    "LOW": "소비재·리테일",
    "TGT": "소비재·리테일",
    "NKE": "소비재·리테일",
    "MCD": "소비재·리테일",
    "SBUX": "소비재·리테일",
    "CMG": "소비재·리테일",
    "BKNG": "소비재·리테일",
    "TJX": "소비재·리테일",
    "PG": "소비재·리테일",
    "KO": "소비재·리테일",
    "PEP": "소비재·리테일",
    "CAT": "물류·산업·방산",
    "UNP": "물류·산업·방산",
    "FDX": "물류·산업·방산",
    "UPS": "물류·산업·방산",
    "DE": "물류·산업·방산",
    "LMT": "물류·산업·방산",
    "RTX": "물류·산업·방산",
    "NOC": "물류·산업·방산",
    "HON": "물류·산업·방산",
    "ETN": "물류·산업·방산",
    "GE": "물류·산업·방산",
    "CSX": "물류·산업·방산",
    "LLY": "헬스케어·바이오",
    "JNJ": "헬스케어·바이오",
    "UNH": "헬스케어·바이오",
    "ABBV": "헬스케어·바이오",
    "MRK": "헬스케어·바이오",
    "PFE": "헬스케어·바이오",
    "TMO": "헬스케어·바이오",
    "ABT": "헬스케어·바이오",
    "ISRG": "헬스케어·바이오",
    "SYK": "헬스케어·바이오",
    "VRTX": "헬스케어·바이오",
    "REGN": "헬스케어·바이오",
    "XOM": "에너지·원자재·유틸",
    "CVX": "에너지·원자재·유틸",
    "COP": "에너지·원자재·유틸",
    "SLB": "에너지·원자재·유틸",
    "FCX": "에너지·원자재·유틸",
    "NEM": "에너지·원자재·유틸",
    "LIN": "에너지·원자재·유틸",
    "NEE": "에너지·원자재·유틸",
    "SO": "에너지·원자재·유틸",
    "VST": "에너지·원자재·유틸",
    "NFLX": "통신·미디어",
    "DIS": "통신·미디어",
    "TMUS": "통신·미디어",
    "VZ": "통신·미디어",
    "T": "통신·미디어",
    "AMT": "리츠·인프라",
    "PLD": "리츠·인프라",
    "EQIX": "리츠·인프라",
    "O": "리츠·인프라",
    "IWM": "섹터·채권 ETF",
    "TLT": "섹터·채권 ETF",
    "XLF": "섹터·채권 ETF",
    "XLI": "섹터·채권 ETF",
    "XLE": "섹터·채권 ETF",
    "XLV": "섹터·채권 ETF",
    "HYG": "섹터·채권 ETF"
}

DECISION_KO = {
    "PLAN_BUY": "매수 검토",
    "CAPPED": "한도 보류",
    "BLOCKED": "제외",
    "SKIP": "관망",
    "NO_DATA": "데이터 부족",
}
DECISION_COLORS = {
    "매수 검토": "#23533A",
    "한도 보류": "#8C5E26",
    "제외": "#8C3B32",
    "관망": "#5F5B53",
    "데이터 부족": "#7A746A",
    "코어": "#2C3531",
}
DECISION_BG = {
    "매수 검토": "#E6F0EA",
    "한도 보류": "#F5ECDC",
    "제외": "#F4E4E2",
    "관망": "#EFECE6",
    "데이터 부족": "#ECE7DE",
    "코어": "#EAE8E2",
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
    "balanced": "균형형",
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
    "#2C6E49",  # Forest Green
    "#1F3A5F",  # Deep Navy
    "#B5651D",  # Bronze
    "#B5432A",  # Terracotta
    "#5B6C8D",  # Slate
    "#6E4C7A",  # Plum
    "#1E7A7A",  # Teal
    "#3D3A35",  # Charcoal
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
header[data-testid="stHeader"],
[data-testid="stToolbar"] {{
  background: transparent !important;
  box-shadow: none !important;
}}
.block-container {{ padding-top: 3.0rem !important; padding-bottom: 2.6rem !important; max-width: 1240px; box-sizing: border-box; }}
.sr-brand-title {{ font-size: 1.66rem; font-weight: 800; color: {INK_CHARCOAL}; letter-spacing: -0.02em; line-height: 1.15; margin: 0; font-family: Georgia, "Noto Serif KR", serif; }}
.sr-brand-meta {{ font-size: 0.84rem; color: {TEXT_MUTED}; font-weight: 500; margin-top: 4px; font-variant-numeric: tabular-nums; }}
.sr-bento {{ background: {BG_CARD}; border: 1px solid {BORDER_HAIRLINE}; border-radius: 14px; box-shadow: 0 4px 16px rgba(31, 36, 33, 0.05); padding: 18px 22px; margin-bottom: 14px; }}
.sr-bento-title {{ font-size: 17px; font-weight: 700; color: {INK_CHARCOAL}; margin: 0 0 12px 0; display: flex; align-items: center; justify-content: space-between; letter-spacing: -0.01em; }}
.sr-bento-sub {{ font-size: 13px; font-weight: 600; color: {TEXT_MUTED}; }}
.sr-brief-row {{ display: flex; align-items: flex-start; gap: 11px; padding: 8px 0; border-bottom: 1px solid #EFEAE0; font-size: 15px; line-height: 1.6; color: {INK_CHARCOAL}; }}
.sr-brief-row:last-child {{ border-bottom: none; padding-bottom: 2px; }}
.sr-num-dot {{ flex: 0 0 auto; width: 25px; height: 25px; border-radius: 999px; background: #F5ECDC; color: {BRONZE_AMBER}; border: 1px solid #E8D8BC; font-size: 12px; font-weight: 800; display: inline-flex; align-items: center; justify-content: center; font-variant-numeric: tabular-nums; margin-top: 1px; }}
.sr-swing-row {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 10px 0; border-bottom: 1px solid #EFEAE0; font-variant-numeric: tabular-nums; }}
.sr-swing-row:last-child {{ border-bottom: none; padding-bottom: 2px; }}
.sr-swing-name {{ font-size: 15px; font-weight: 700; color: {INK_CHARCOAL}; }}
.sr-swing-sub {{ font-size: 13px; color: {TEXT_MUTED}; margin-top: 2px; }}
.sr-pill {{ display: inline-flex; align-items: center; padding: 3px 10px; border-radius: 999px; font-size: 12.5px; font-weight: 700; white-space: nowrap; font-variant-numeric: tabular-nums; letter-spacing: -0.01em; }}
.sr-form-badge {{ display: inline-flex; align-items: center; padding: 2px 8px; border-radius: 6px; font-size: 12px; font-weight: 700; background: #F2ECE1; color: {INK_CHARCOAL}; border: 1px solid #E2DBD0; white-space: nowrap; font-variant-numeric: tabular-nums; }}
.sr-badge-grid {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 16px; }}
.sr-stat-card {{ background: {BG_CARD}; border: 1px solid {BORDER_HAIRLINE}; border-radius: 14px; box-shadow: 0 4px 16px rgba(31, 36, 33, 0.05); padding: 14px 18px; }}
.sr-stat-label {{ font-size: 13.5px; font-weight: 600; color: {TEXT_MUTED}; margin-bottom: 4px; }}
.sr-stat-val {{ font-size: 1.48rem; font-weight: 800; font-variant-numeric: tabular-nums; line-height: 1.15; }}
.sr-mini-grid {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; margin-bottom: 14px; }}
.sr-mini-card {{ background: #FAF7F1; border: 1px solid {BORDER_HAIRLINE}; border-radius: 12px; padding: 14px 16px; }}
.sr-mini-title {{ font-size: 17px; font-weight: 700; color: {INK_CHARCOAL}; margin: 0 0 8px 0; }}
.sr-mini-sub {{ font-size: 14px; font-weight: 700; color: {BRONZE_AMBER}; margin: 12px 0 6px 0; }}
.sr-mini-row {{ display: flex; justify-content: space-between; align-items: center; padding: 6px 0; border-bottom: 1px solid #ECE6DA; font-size: 15px; font-variant-numeric: tabular-nums; line-height: 1.45; }}
.sr-mini-row:last-child {{ border-bottom: none; padding-bottom: 2px; }}
.sr-preset-grid {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; margin: 10px 0 16px 0; }}
.sr-preset-card {{ background: {BG_CARD}; border: 1px solid {BORDER_HAIRLINE}; border-radius: 14px; box-shadow: 0 4px 16px rgba(31, 36, 33, 0.05); padding: 16px 18px; display: flex; flex-direction: column; gap: 8px; }}
.sr-preset-head {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; }}
.sr-preset-name {{ font-size: 16px; font-weight: 700; color: {INK_CHARCOAL}; }}
.sr-preset-count {{ font-size: 26px; font-weight: 800; color: {FOREST_GREEN}; font-variant-numeric: tabular-nums; line-height: 1.1; }}
.sr-preset-meta {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px 10px; font-size: 13.5px; color: {TEXT_MUTED}; font-variant-numeric: tabular-nums; padding-top: 6px; border-top: 1px solid #EFEAE0; }}
.sr-preset-meta b {{ color: {INK_CHARCOAL}; }}
.sr-preset-chips {{ display: flex; flex-wrap: wrap; gap: 6px; padding-top: 4px; }}
.sr-chip {{ display: inline-flex; align-items: center; padding: 3px 9px; border-radius: 999px; background: #F5F1E8; border: 1px solid #E2DBD0; color: {INK_CHARCOAL}; font-size: 12.5px; font-weight: 600; white-space: nowrap; }}
.sr-table-card {{ background: {BG_CARD}; border: 1px solid {BORDER_HAIRLINE}; border-radius: 14px; box-shadow: 0 4px 16px rgba(31, 36, 33, 0.05); overflow-x: auto; margin-bottom: 16px; }}
.sr-table {{ width: 100%; border-collapse: collapse; font-size: 14.5px; font-variant-numeric: tabular-nums; color: {INK_CHARCOAL}; }}
.sr-table th {{ text-align: left; padding: 12px 14px; font-size: 13px; font-weight: 700; color: {TEXT_MUTED}; background: #FAF7F1; border-bottom: 1px solid {BORDER_HAIRLINE}; white-space: nowrap; }}
.sr-table th.num, .sr-table td.num {{ text-align: right; white-space: nowrap; }}
.sr-table th.ctr, .sr-table td.ctr {{ text-align: center; white-space: nowrap; }}
.sr-table td {{ padding: 12px 14px; border-bottom: 1px solid #ECE6DA; vertical-align: middle; line-height: 1.4; }}
.sr-table tr:last-child td {{ border-bottom: none; }}
.sr-table tbody tr:hover {{ background: #FAF6EE; }}
.sr-brief-link, .sr-brief-link:link, .sr-brief-link:visited {{ color: {FOREST_GREEN} !important; text-decoration: none !important; font-weight: 700; font-size: 14px; white-space: nowrap; }}
.sr-brief-link:hover {{ color: #1E4E33 !important; text-decoration: underline !important; }}
.sr-muted {{ font-size: 14px; color: {TEXT_MUTED}; }}
.sr-section-title {{ font-size: 17px; font-weight: 700; color: {INK_CHARCOAL}; margin: 18px 0 10px 0; letter-spacing: -0.01em; }}
.sr-footer {{ margin-top: 26px; padding-top: 12px; border-top: 1px solid {BORDER_HAIRLINE}; font-size: 13px; color: {TEXT_MUTED}; }}
.sr-pos {{ color: {FOREST_GREEN}; font-weight: 700; }}
.sr-neg {{ color: #B5432A; font-weight: 700; }}
.sr-dd-deep {{ color: #9E3824; font-weight: 700; }}
.stTabs [data-baseweb="tab-list"], div[data-baseweb="tab-list"] {{ background: #EFE9DD !important; border: 1px solid #DFD7C8 !important; border-radius: 14px !important; padding: 6px !important; gap: 6px !important; width: 100% !important; margin: 6px 0 18px 0 !important; box-shadow: 0 3px 12px rgba(31, 36, 33, 0.04) !important; }}
.stTabs div[data-baseweb="tab-highlight"], div[data-baseweb="tab-highlight"] {{ display: none !important; height: 0 !important; }}
.stTabs div[data-baseweb="tab-border"], div[data-baseweb="tab-border"] {{ display: none !important; height: 0 !important; }}
.stTabs button[data-baseweb="tab"], button[data-baseweb="tab"] {{ flex: 1 1 0 !important; justify-content: center !important; border-radius: 10px !important; padding: 10px 18px !important; font-size: 15.5px !important; font-weight: 600 !important; color: #4A463F !important; background: transparent !important; border: none !important; transition: all 0.16s ease !important; white-space: nowrap !important; height: auto !important; }}
.stTabs button[data-baseweb="tab"]:hover, button[data-baseweb="tab"]:hover {{ background: rgba(255, 253, 249, 0.72) !important; color: #1F2421 !important; }}
.stTabs button[data-baseweb="tab"][aria-selected="true"], button[data-baseweb="tab"][aria-selected="true"] {{ background: #2C6E49 !important; color: #FFFDF9 !important; font-weight: 700 !important; box-shadow: 0 3px 10px rgba(44, 110, 73, 0.24) !important; }}
.stTabs button[data-baseweb="tab"][aria-selected="true"] p, button[data-baseweb="tab"][aria-selected="true"] p, button[data-baseweb="tab"][aria-selected="true"] div {{ color: #FFFDF9 !important; font-weight: 700 !important; }}
div[data-testid="stVerticalBlockBorderWrapper"] {{ background: {BG_CARD} !important; border: 1px solid {BORDER_HAIRLINE} !important; border-radius: 14px !important; box-shadow: 0 4px 16px rgba(31, 36, 33, 0.05) !important; padding: 16px 18px 10px 18px !important; }}
div[data-testid="stVerticalBlockBorderWrapper"] > div {{ background: {BG_CARD} !important; }}
div[data-testid="stExpander"] {{ background: {BG_CARD}; border: 1px solid {BORDER_HAIRLINE}; border-radius: 14px; box-shadow: 0 4px 14px rgba(31, 36, 33, 0.04); margin-bottom: 16px; }}
div[data-testid="stExpanderDetails"] {{ padding: 10px 18px 22px 18px !important; }}
div[data-testid="stRadio"] > div[role="radiogroup"] {{ gap: 6px; }}
div[data-testid="stMultiSelect"] span[data-baseweb="tag"] svg {{ fill: #FFFDF9 !important; color: #FFFDF9 !important; }}
div[data-testid="stMultiSelect"] span[data-baseweb="tag"]:nth-of-type(1), div[data-testid="stMultiSelect"] span[data-baseweb="tag"]:nth-child(1) {{ background-color: #2C6E49 !important; color: #FFFDF9 !important; border: none !important; }}
div[data-testid="stMultiSelect"] span[data-baseweb="tag"]:nth-of-type(2), div[data-testid="stMultiSelect"] span[data-baseweb="tag"]:nth-child(2) {{ background-color: #1F3A5F !important; color: #FFFDF9 !important; border: none !important; }}
div[data-testid="stMultiSelect"] span[data-baseweb="tag"]:nth-of-type(3), div[data-testid="stMultiSelect"] span[data-baseweb="tag"]:nth-child(3) {{ background-color: #B5651D !important; color: #FFFDF9 !important; border: none !important; }}
div[data-testid="stMultiSelect"] span[data-baseweb="tag"]:nth-of-type(4), div[data-testid="stMultiSelect"] span[data-baseweb="tag"]:nth-child(4) {{ background-color: #B5432A !important; color: #FFFDF9 !important; border: none !important; }}
div[data-testid="stMultiSelect"] span[data-baseweb="tag"]:nth-of-type(5), div[data-testid="stMultiSelect"] span[data-baseweb="tag"]:nth-child(5) {{ background-color: #5B6C8D !important; color: #FFFDF9 !important; border: none !important; }}
div[data-testid="stMultiSelect"] span[data-baseweb="tag"]:nth-of-type(6), div[data-testid="stMultiSelect"] span[data-baseweb="tag"]:nth-child(6) {{ background-color: #6E4C7A !important; color: #FFFDF9 !important; border: none !important; }}
div[data-testid="stMultiSelect"] span[data-baseweb="tag"]:nth-of-type(7), div[data-testid="stMultiSelect"] span[data-baseweb="tag"]:nth-child(7) {{ background-color: #1E7A7A !important; color: #FFFDF9 !important; border: none !important; }}
div[data-testid="stMultiSelect"] span[data-baseweb="tag"]:nth-of-type(8), div[data-testid="stMultiSelect"] span[data-baseweb="tag"]:nth-child(8) {{ background-color: #3D3A35 !important; color: #FFFDF9 !important; border: none !important; }}

.sr-masthead-row {{ display: flex; align-items: center; gap: 11px; }}
.sr-radar-icon {{ flex: 0 0 auto; display: inline-flex; align-items: center; justify-content: center; width: 34px; height: 34px; border-radius: 10px; background: #E9F2EC; border: 1px solid #CBE0D2; }}
.sr-eyebrow {{ font-size: 11px; font-weight: 700; letter-spacing: 0.14em; color: #9A7B56; text-transform: uppercase; line-height: 1.1; margin-bottom: 2px; }}
.sr-status-pills {{ display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 10px; margin-bottom: 18px; }}
.sr-masthead-spacer {{ height: 10px; }}
.sr-meta-pill {{ display: inline-flex; align-items: center; gap: 5px; padding: 3px 10px; border-radius: 999px; font-size: 12.5px; font-weight: 600; background: #EFEAE0; border: 1px solid #E2DBD0; color: #4A463F; white-space: nowrap; font-variant-numeric: tabular-nums; }}
.sr-meta-pill-ok {{ background: #E6F0EA; border-color: #C7DFD0; color: #23533A; }}
.sr-meta-pill-warn {{ background: #F5ECDC; border-color: #E7D5B4; color: #8C5E26; }}
.sr-meta-pill-err {{ background: #F4E4E2; border-color: #E5C7C3; color: #8C3B32; }}
.sr-status-dot {{ width: 7px; height: 7px; border-radius: 999px; background: currentColor; display: inline-block; }}
div.st-key-v41_currency div[role="radiogroup"] {{ display: inline-flex !important; flex-direction: row !important; gap: 2px !important; background: #EAE3D7; border: 1px solid #DDD4C5; border-radius: 999px; padding: 3px; width: fit-content; float: right; }}
div.st-key-v41_currency div[role="radiogroup"] > label {{ margin: 0 !important; padding: 5px 14px !important; border-radius: 999px !important; cursor: pointer; font-size: 13px !important; font-weight: 700 !important; color: #5F5B53 !important; background: transparent !important; transition: all 0.15s ease; }}
div.st-key-v41_currency div[role="radiogroup"] > label > div:first-child, div.st-key-v41_currency div[role="radiogroup"] > label > div:first-of-type, div.st-key-v41_currency input[type="radio"] {{ display: none !important; width: 0 !important; height: 0 !important; }}
div.st-key-v41_currency div[role="radiogroup"] > label[data-checked="true"], div.st-key-v41_currency div[role="radiogroup"] > label:has(input:checked) {{ background: #2C6E49 !important; color: #FFFDF9 !important; box-shadow: 0 2px 6px rgba(44, 110, 73, 0.25); }}
div.st-key-v41_currency div[role="radiogroup"] > label[data-checked="true"] p, div.st-key-v41_currency div[role="radiogroup"] > label:has(input:checked) p {{ color: #FFFDF9 !important; font-weight: 700 !important; }}
div.st-key-v41_chart_mode div[role="radiogroup"] {{ display: flex !important; flex-wrap: wrap !important; gap: 8px !important; margin: 4px 0 12px 0; }}
div.st-key-v41_chart_mode div[role="radiogroup"] > label {{ margin: 0 !important; padding: 8px 14px !important; border-radius: 999px !important; border: 1px solid #E2DBD0 !important; background: #FFFDF9 !important; cursor: pointer; font-size: 13.5px !important; font-weight: 600 !important; color: #4A463F !important; box-shadow: 0 2px 6px rgba(31, 36, 33, 0.03); }}
div.st-key-v41_chart_mode div[role="radiogroup"] > label > div:first-child {{ display: none !important; }}
div.st-key-v41_chart_mode div[role="radiogroup"] > label[data-checked="true"], div.st-key-v41_chart_mode div[role="radiogroup"] > label:has(input:checked) {{ background: #2C6E49 !important; border-color: #2C6E49 !important; color: #FFFDF9 !important; box-shadow: 0 3px 10px rgba(44, 110, 73, 0.22); }}
div.st-key-v41_chart_mode div[role="radiogroup"] > label[data-checked="true"] p, div.st-key-v41_chart_mode div[role="radiogroup"] > label:has(input:checked) p {{ color: #FFFDF9 !important; font-weight: 700 !important; }}
.sr-insight-banner {{ display: flex; align-items: center; gap: 9px; background: #F5F1E8; border: 1px solid #E5DEC9; border-left: 3.5px solid #2C6E49; border-radius: 10px; padding: 10px 14px; margin: 2px 0 12px 0; font-size: 14.5px; color: #1F2421; line-height: 1.5; font-variant-numeric: tabular-nums; }}
.sr-insight-tag {{ flex: 0 0 auto; font-size: 11.5px; font-weight: 800; color: #2C6E49; background: #E6F0EA; border-radius: 999px; padding: 2px 8px; letter-spacing: 0.02em; }}
.sr-read-guide {{ margin: 8px 0 2px 0; padding-top: 9px; border-top: 1px solid #EFEAE0; font-size: 13.5px; color: #6B665D; line-height: 1.5; }}
.sr-read-guide b {{ color: #8C6A43; font-weight: 700; }}

.stButton button[kind="primary"], button[data-testid="stBaseButton-primary"], button[data-testid="baseButton-primary"] {{
  background: #2C6E49 !important;
  color: #FFFDF9 !important;
  border: 1px solid #2C6E49 !important;
  border-radius: 10px !important;
  font-weight: 700 !important;
  font-size: 14px !important;
  padding: 0.48rem 0.75rem !important;
  box-shadow: 0 2px 8px rgba(44, 110, 73, 0.22) !important;
  transition: all 0.14s ease !important;
}}
.stButton button[kind="primary"] p, button[data-testid="stBaseButton-primary"] p, button[data-testid="baseButton-primary"] p {{
  color: #FFFDF9 !important;
  font-weight: 700 !important;
  font-size: 14px !important;
}}
.stButton button[kind="secondary"], button[data-testid="stBaseButton-secondary"], button[data-testid="baseButton-secondary"] {{
  background: #FAF7F1 !important;
  color: #1F2421 !important;
  border: 1px solid #DFD7C8 !important;
  border-radius: 10px !important;
  font-weight: 600 !important;
  font-size: 14px !important;
  padding: 0.48rem 0.75rem !important;
  box-shadow: none !important;
  transition: all 0.14s ease !important;
}}
.stButton button[kind="secondary"]:hover, button[data-testid="stBaseButton-secondary"]:hover, button[data-testid="baseButton-secondary"]:hover {{
  background: #EFE9DD !important;
  border-color: #CBBFA9 !important;
  color: #1F2421 !important;
}}
.stButton button[kind="secondary"] p, button[data-testid="stBaseButton-secondary"] p, button[data-testid="baseButton-secondary"] p {{
  color: #1F2421 !important;
  font-weight: 600 !important;
  font-size: 14px !important;
}}
.sr-nav-divider {{ height: 1px; background: #E5DED1; margin: 12px 0 16px 0; }}
.sr-filter-bar-marker {{ display: none !important; }}
div[data-testid="stElementContainer"]:has(.sr-filter-bar-marker),
div[data-testid="element-container"]:has(.sr-filter-bar-marker) {{
  display: none !important;
  height: 0 !important;
  margin: 0 !important;
  padding: 0 !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-filter-bar-marker),
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-filter-bar-marker) {{
  background: #FFFDF9 !important;
  border: 1px solid #E5DDD0 !important;
  border-radius: 14px !important;
  padding: 14px 16px 14px 16px !important;
  box-shadow: 0 3px 12px rgba(31, 36, 33, 0.04) !important;
  margin: 6px 0 12px 0 !important;
  gap: 0 !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-filter-bar-marker) div[data-testid="stHorizontalBlock"],
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-filter-bar-marker) div[data-testid="stHorizontalBlock"] {{
  width: 100% !important;
  align-items: flex-end !important;
  gap: 10px !important;
  margin: 0 !important;
  padding: 0 !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-filter-bar-marker) div[data-testid="stColumn"],
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-filter-bar-marker) div[data-testid="stColumn"] {{
  display: flex !important;
  flex-direction: column !important;
  justify-content: flex-end !important;
  min-width: 0 !important;
  padding: 0 !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-filter-bar-marker) div[data-testid="stColumn"] > div,
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-filter-bar-marker) div[data-testid="stColumn"] > div,
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-filter-bar-marker) div[data-testid="stElementContainer"],
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-filter-bar-marker) div[data-testid="stElementContainer"],
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-filter-bar-marker) div[data-testid="element-container"],
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-filter-bar-marker) div[data-testid="element-container"] {{
  width: 100% !important;
  max-width: 100% !important;
  box-sizing: border-box !important;
  margin: 0 !important;
  padding: 0 !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-filter-bar-marker) div[data-testid="stSelectbox"],
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-filter-bar-marker) div[data-testid="stSelectbox"],
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-filter-bar-marker) div[data-testid="stTextInput"],
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-filter-bar-marker) div[data-testid="stTextInput"] {{
  margin: 0 !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-filter-bar-marker) div[data-testid="stCheckbox"],
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-filter-bar-marker) div[data-testid="stCheckbox"] {{
  width: 100% !important;
  max-width: 100% !important;
  flex: 1 1 100% !important;
  min-height: 40px !important;
  height: 40px !important;
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
  margin: 0 !important;
  padding: 0 12px !important;
  box-sizing: border-box !important;
  border-radius: 10px !important;
  border: 1px solid #DFD7C8 !important;
  background: #FAF7F1 !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-filter-bar-marker) div[data-testid="stCheckbox"] label,
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-filter-bar-marker) div[data-testid="stCheckbox"] label,
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-filter-bar-marker) label[data-baseweb="checkbox"],
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-filter-bar-marker) label[data-baseweb="checkbox"] {{
  width: 100% !important;
  max-width: 100% !important;
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
  box-sizing: border-box !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-filter-bar-marker) div[data-testid="stCheckbox"] label,
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-filter-bar-marker) div[data-testid="stCheckbox"] label,
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-filter-bar-marker) div[data-testid="stCheckbox"] label > div,
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-filter-bar-marker) div[data-testid="stCheckbox"] label > div,
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-filter-bar-marker) div[data-testid="stCheckbox"] p,
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-filter-bar-marker) div[data-testid="stCheckbox"] p {{
  background: transparent !important;
  margin: 0 !important;
  white-space: nowrap !important;
}}
.sr-lab-selector-marker {{ display: none; }}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-lab-selector-marker),
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-lab-selector-marker) {{
  background: #FFFDF9 !important;
  border: 1px solid #E5DDD0 !important;
  border-radius: 14px !important;
  padding: 14px 16px !important;
  box-shadow: 0 3px 12px rgba(31, 36, 33, 0.04) !important;
  margin-bottom: 14px !important;
}}
.sr-lab-grid-2 {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin-bottom: 12px; align-items: stretch; }}
.sr-lab-pillar {{ display: flex; flex-direction: column; height: 100%; box-sizing: border-box; padding: 15px 17px !important; }}
.sr-lab-pillar-foot {{ margin-top: auto; padding-top: 6px; }}
.sr-lab-badge {{ display: inline-flex; align-items: center; padding: 3px 9px; border-radius: 999px; font-size: 12px; font-weight: 700; white-space: nowrap; }}
.sr-kpi-grid-2x2 {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; margin-bottom: 9px; }}
.sr-kpi-tile {{ background: #FAF7F1; border: 1px solid #EAE2D5; border-radius: 10px; padding: 8px 10px; }}
.sr-kpi-tile-lbl {{ font-size: 12.5px; color: #554F46; font-weight: 600; margin-bottom: 3px; }}
.sr-kpi-tile-val {{ font-size: 15px; font-weight: 700; color: {INK_CHARCOAL}; font-variant-numeric: tabular-nums; line-height: 1.25; }}
.sr-hbar-group {{ margin: 0 0 8px 0; }}
.sr-hbar-head {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; font-size: 13px; margin-bottom: 4px; }}
.sr-hbar-lbl {{ font-weight: 600; color: {INK_CHARCOAL}; }}
.sr-hbar-val {{ font-weight: 700; color: {INK_CHARCOAL}; font-variant-numeric: tabular-nums; white-space: nowrap; }}
.sr-hbar-sub {{ font-size: 12.5px; color: #554F46; margin-top: 3px; line-height: 1.35; }}
.sr-hbar-track {{ height: 9px; border-radius: 999px; background: #EFE9DE; overflow: hidden; position: relative; }}
.sr-hbar-fill {{ height: 100%; border-radius: 999px; }}
.sr-vol-scale {{ display: flex; justify-content: space-between; font-size: 11.5px; color: #5A544B; margin-top: 3px; }}
.sr-takeaway-box {{ background: #FAF7F1; border: 1px solid #EAE2D5; border-radius: 10px; padding: 8px 11px; font-size: 13px; color: {INK_CHARCOAL}; line-height: 1.42; margin-bottom: 8px; }}
.sr-chip-row {{ display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }}
.sr-pill-chip {{ display: inline-flex; align-items: center; gap: 4px; padding: 4px 10px; border-radius: 999px; font-size: 12.5px; font-weight: 600; background: #FAF7F1; border: 1px solid #E2D9C9; color: {INK_CHARCOAL}; white-space: nowrap; }}
.sr-mini-split {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin-top: 8px; }}
.sr-mini-stat {{ background: #FAF7F1; border: 1px solid #EAE2D5; border-radius: 10px; padding: 8px 10px; }}
.sr-mini-stat-k {{ font-size: 12px; color: #554F46; font-weight: 600; margin-bottom: 2px; }}
.sr-mini-stat-v {{ font-size: 13.5px; color: {INK_CHARCOAL}; font-weight: 700; font-variant-numeric: tabular-nums; }}
.sr-rsi-track {{ position: relative; height: 10px; border-radius: 999px; overflow: visible; display: flex; margin: 5px 0 3px 0; }}
.sr-rsi-seg-lo {{ width: 30%; background: #D7E8DF; border-radius: 999px 0 0 999px; }}
.sr-rsi-seg-mid {{ width: 40%; background: #E9E2D4; }}
.sr-rsi-seg-hi {{ width: 30%; background: #F1D7D2; border-radius: 0 999px 999px 0; }}
.sr-rsi-dot {{ position: absolute; top: 50%; width: 14px; height: 14px; border-radius: 50%; background: #1F2421; border: 2px solid #FFFDF9; transform: translate(-50%, -50%); box-shadow: 0 1px 4px rgba(0,0,0,0.22); }}
.sr-ma-chips {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px; margin: 8px 0 10px 0; }}
.sr-ma-chip {{ background: #FAF7F1; border: 1px solid #EAE2D5; border-radius: 8px; padding: 6px 4px; text-align: center; }}
.sr-ma-chip-k {{ font-size: 11.5px; color: #554F46; font-weight: 600; }}
.sr-ma-chip-v {{ font-size: 13px; font-weight: 700; font-variant-numeric: tabular-nums; margin-top: 1px; }}
.sr-surp-grid {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 5px; margin: 4px 0 8px 0; }}
.sr-surp-chip {{ border-radius: 8px; padding: 6px 6px; text-align: center; border: 1px solid #EAE2D5; background: #FAF7F1; }}
.sr-surp-k {{ font-size: 11px; color: #554F46; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.sr-surp-v {{ font-size: 13px; font-weight: 700; font-variant-numeric: tabular-nums; margin-top: 1px; }}
.sr-mini-news {{ display: flex; flex-direction: column; gap: 5px; margin: 0 0 8px 0; }}
.sr-mini-news-row {{ display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 6px 9px; border-radius: 8px; background: #FAF7F1; border: 1px solid #EAE2D5; }}
.sr-mini-news-t {{ font-size: 12.5px; color: {INK_CHARCOAL}; font-weight: 500; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0; flex: 1; }}
.sr-mini-news-a {{ font-size: 12px; font-weight: 700; color: #2C6E49; text-decoration: none; white-space: nowrap; flex-shrink: 0; }}
.sr-mini-news-a:hover {{ text-decoration: underline; }}
.sr-trend-3 {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; margin: 0 0 10px 0; }}
.sr-trend-cell {{ display: flex; align-items: center; justify-content: center; gap: 5px; background: #FAF7F1; border: 1px solid #EAE2D5; border-radius: 8px; padding: 6px 6px; font-size: 12.5px; font-weight: 600; color: {INK_CHARCOAL}; white-space: nowrap; }}
.sr-trend-dot {{ width: 7px; height: 7px; border-radius: 50%; display: inline-block; flex-shrink: 0; }}
.sr-lab-grid-4 {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin-bottom: 12px; }}
.sr-lab-kv {{ display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 8px 0; border-bottom: 1px solid #EFE9DE; font-size: 13.5px; }}
.sr-lab-kv:last-child {{ border-bottom: none; }}
.sr-lab-k {{ color: {TEXT_MUTED}; font-weight: 500; }}
.sr-lab-v {{ color: {INK_CHARCOAL}; font-weight: 700; text-align: right; }}
.sr-range-track {{ position: relative; height: 10px; background: #ECE6DA; border-radius: 999px; margin: 12px 0 8px 0; overflow: visible; }}
.sr-range-fill {{ position: absolute; top: 0; bottom: 0; border-radius: 999px; background: #2C6E49; opacity: 0.28; }}
.sr-range-dot {{ position: absolute; top: 50%; width: 14px; height: 14px; border-radius: 999px; background: #1F2421; border: 2px solid #FFFDF9; transform: translate(-50%, -50%); box-shadow: 0 2px 6px rgba(31,36,33,0.28); }}
.sr-range-mean {{ position: absolute; top: -3px; bottom: -3px; width: 2px; background: #2C6E49; transform: translateX(-50%); }}
.sr-consensus-bar {{ display: flex; height: 12px; width: 100%; border-radius: 999px; overflow: hidden; background: #ECE6DA; margin: 8px 0 10px 0; }}
.sr-val-row {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; padding: 9px 0; border-bottom: 1px solid #EFE9DE; }}
.sr-val-row:last-child {{ border-bottom: none; }}
.sr-val-name {{ font-size: 13.5px; font-weight: 700; color: {INK_CHARCOAL}; }}
.sr-val-desc {{ font-size: 12.5px; color: {TEXT_MUTED}; margin-top: 2px; line-height: 1.4; }}
.sr-news-row {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; padding: 8px 0; border-bottom: 1px solid #EFE9DE; }}
.sr-news-row:last-child {{ border-bottom: none; }}
.sr-news-title {{ font-size: 13.5px; font-weight: 600; color: {INK_CHARCOAL}; line-height: 1.4; }}
.sr-news-meta {{ font-size: 12px; color: {TEXT_MUTED}; margin-top: 2px; }}
.sr-open-link {{ color: #2C6E49 !important; font-weight: 700; font-size: 12.5px; text-decoration: none; white-space: nowrap; padding: 3px 8px; border-radius: 8px; background: #EAF2ED; }}
.sr-open-link:hover {{ background: #DCEAE2; }}
@media (max-width: 820px) {{
  .sr-lab-grid-2 {{ grid-template-columns: 1fr; }}
  .sr-lab-grid-4 {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }}
}}
.sr-kpi-card {{
  background: #FFFDF9;
  border: 1px solid #E2DBD0;
  border-radius: 14px;
  margin: 0 !important;
  padding: 14px 16px 12px 16px;
  box-shadow: 0 3px 12px rgba(31, 36, 33, 0.04);
  margin-bottom: 6px;
  transition: all 0.14s ease;
}}
.sr-kpi-card-top {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}}
.sr-kpi-tag {{
  font-size: 11px;
  font-weight: 700;
  padding: 2px 7px;
  border-radius: 999px;
  white-space: nowrap;
}}
.sr-ov-wrap {{
  position: relative;
  width: 100%;
  margin-bottom: 10px;
  pointer-events: none !important;
  box-sizing: border-box !important;
}}
.sr-ov-wrap * {{
  pointer-events: none !important;
  box-sizing: border-box !important;
}}
.sr-ov-card {{
  background: #FFFDF9;
  border: 1px solid #E2DBD0;
  border-radius: 14px;
  margin: 0 !important;
  box-shadow: 0 3px 12px rgba(31, 36, 33, 0.04);
  box-sizing: border-box;
  overflow: hidden;
  pointer-events: none;
  transition: transform 0.14s ease, box-shadow 0.14s ease, border-color 0.14s ease;
}}
.sr-ov-card-kpi {{ height: 92px; padding: 14px 16px 12px 16px; }}
.sr-ov-card-strategy {{ height: 172px; padding: 14px 16px 12px 16px; display: flex; flex-direction: column; justify-content: space-between; }}
.sr-ov-card-sector {{ height: 76px; padding: 12px 14px; display: flex; align-items: center; justify-content: space-between; gap: 8px; }}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-ov-card),
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-ov-card) {{
  position: relative !important;
  display: flex !important;
  flex-direction: column !important;
  gap: 0 !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-ov-card) > div[data-testid="stElementContainer"]:has(button),
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-ov-card) > div[data-testid="element-container"]:has(button) {{
  position: absolute !important;
  inset: 0 !important;
  width: 100% !important;
  height: 100% !important;
  margin: 0 !important;
  padding: 0 !important;
  z-index: 50 !important;
  pointer-events: auto !important;
  cursor: pointer !important;
  opacity: 0 !important;
  border: none !important;
  background: transparent !important;
  overflow: hidden !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-ov-card) div[data-testid="stButton"],
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-ov-card) div[data-testid="stButton"] {{
  width: 100% !important;
  height: 100% !important;
  margin: 0 !important;
  padding: 0 !important;
  opacity: 0 !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-ov-card) button,
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-ov-card) button {{
  width: 100% !important;
  height: 100% !important;
  min-height: 0 !important;
  margin: 0 !important;
  padding: 0 !important;
  opacity: 0 !important;
  pointer-events: auto !important;
  cursor: pointer !important;
  border: none !important;
  background: transparent !important;
  box-shadow: none !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-ov-card):has(button:hover) .sr-ov-card {{
  transform: translateY(-1px);
  box-shadow: 0 6px 18px rgba(31, 36, 33, 0.08);
}}
.sr-core-footer-wrap {{ margin-top: 22px; }}
.sr-core-footer-wrap div[data-testid="stExpander"] {{ background: transparent !important; border: 1px dashed #DFD8CB !important; border-radius: 10px !important; box-shadow: none !important; opacity: 0.78; margin-bottom: 6px; }}
.sr-core-footer-wrap div[data-testid="stExpander"] summary {{ padding: 6px 12px !important; font-size: 12.5px !important; color: #8A8479 !important; font-weight: 500 !important; }}
.sr-core-footer-wrap div[data-testid="stExpander"] summary p {{ font-size: 12.5px !important; color: #8A8479 !important; margin: 0 !important; }}
.sr-core-footer-wrap div[data-testid="stExpanderDetails"] {{ padding: 8px 14px 14px 14px !important; }}

.sr-sector-grid {{ display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin: 6px 0 12px 0; }}
.sr-sector-tile {{ background: #FAF7F1; border: 1px solid #E5DEC9; border-radius: 10px; padding: 10px 12px; display: flex; justify-content: space-between; align-items: center; gap: 8px; font-variant-numeric: tabular-nums; }}
.sr-sector-name {{ font-size: 13.5px; font-weight: 700; color: #1F2421; }}
.sr-sector-meta {{ font-size: 12px; color: #6B665D; margin-top: 2px; }}
.sr-sector-dd {{ font-size: 14px; font-weight: 800; color: #1F2421; white-space: nowrap; }}
.sr-partial-note {{ background: #F8F3E6; border: 1px solid #E6D8B8; border-radius: 10px; padding: 8px 14px; margin: -4px 0 12px 0; font-size: 13.5px; color: #6C5530; line-height: 1.45; }}
@media (max-width: 860px) {{ .sr-badge-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} .sr-mini-grid {{ grid-template-columns: 1fr; }} .sr-preset-grid {{ grid-template-columns: 1fr; }} .sr-sector-grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}

/* v4.9.1 Editorial Masthead Card, Segmented Currency Toggle & Unified Tab Tray */
.sr-masthead-card-marker, .sr-nav-tray-marker, .sr-cur-seg-marker {{ display: none !important; }}
div[data-testid="stElementContainer"]:has(.sr-masthead-card-marker),
div[data-testid="element-container"]:has(.sr-masthead-card-marker),
div[data-testid="stElementContainer"]:has(.sr-nav-tray-marker),
div[data-testid="element-container"]:has(.sr-nav-tray-marker),
div[data-testid="stElementContainer"]:has(.sr-cur-seg-marker),
div[data-testid="element-container"]:has(.sr-cur-seg-marker) {{
  display: none !important;
  height: 0 !important;
  margin: 0 !important;
  padding: 0 !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-masthead-card-marker),
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-masthead-card-marker) {{
  background: #FFFDF9 !important;
  border: 1px solid #E2D9C9 !important;
  border-radius: 16px !important;
  width: 100% !important;
  max-width: 100% !important;
  min-width: 0 !important;
  box-sizing: border-box !important;
  overflow: hidden !important;
  padding: 20px 20px 24px 20px !important;
  box-shadow: 0 4px 16px rgba(31, 36, 33, 0.05), inset 0 -3px 0 #2C6E49, inset 0 -5px 0 #A67C52 !important;
  margin: 0 0 12px 0 !important;
  gap: 0 !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-masthead-card-marker) div[data-testid="stHorizontalBlock"],
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-masthead-card-marker) div[data-testid="stHorizontalBlock"] {{
  width: 100% !important;
  max-width: 100% !important;
  box-sizing: border-box !important;
  margin: 0 !important;
  padding: 0 !important;
  gap: 12px !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-masthead-card-marker) > div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"],
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-masthead-card-marker) > div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {{
  min-width: 0 !important;
  padding: 0 !important;
  margin: 0 !important;
  box-sizing: border-box !important;
}}
.sr-masthead-v491 {{
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 2px 0 14px 0;
}}
.sr-radar-badge-v491 {{
  width: 60px;
  height: 60px;
  border-radius: 15px;
  background: linear-gradient(145deg, #327A52 0%, #245B3C 100%);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-shadow: 0 3px 10px rgba(44, 110, 73, 0.22);
}}
.sr-masthead-text {{ min-width: 0; }}
.sr-eyebrow-v491 {{
  font-size: 0.72rem;
  font-weight: 700;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: #9A7148;
  margin-bottom: 2px;
}}
.sr-brand-title-v491 {{
  font-size: 1.9rem;
  font-weight: 800;
  color: #1F2421;
  letter-spacing: -0.02em;
  line-height: 1.12;
  margin: 0;
  font-family: Georgia, "Noto Serif KR", serif;
}}
.sr-meta-line-v491 {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-top: 7px;
  margin-bottom: 0;
  padding-bottom: 2px;
  line-height: 1.4;
  font-size: 0.84rem;
  color: #554F46;
  font-weight: 500;
  font-variant-numeric: tabular-nums;
}}
.sr-meta-dot-text {{ color: #554F46; font-weight: 500; }}

/* Segmented KRW | USD Pill Container */
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-cur-seg-marker),
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-cur-seg-marker) {{
  background: #F4EFE6 !important;
  border: 1px solid #DFD7C8 !important;
  border-radius: 11px !important;
  padding: 4px !important;
  gap: 0 !important;
  margin: 0 !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-cur-seg-marker) div[data-testid="stHorizontalBlock"],
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-cur-seg-marker) div[data-testid="stHorizontalBlock"] {{
  gap: 4px !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-cur-seg-marker) button,
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-cur-seg-marker) button {{
  min-height: 32px !important;
  height: 32px !important;
  border-radius: 8px !important;
  font-size: 0.82rem !important;
  font-weight: 700 !important;
  padding: 0 10px !important;
  border: none !important;
  box-shadow: none !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-cur-seg-marker) button[kind="secondary"],
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-cur-seg-marker) button[kind="secondary"] {{
  background: transparent !important;
  color: #5A544B !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-cur-seg-marker) button[kind="secondary"]:hover,
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-cur-seg-marker) button[kind="secondary"]:hover {{
  background: rgba(255, 253, 249, 0.7) !important;
  color: #1F2421 !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-cur-seg-marker) button[kind="primary"],
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-cur-seg-marker) button[kind="primary"] {{
  background: #2C6E49 !important;
  color: #FFFFFF !important;
  box-shadow: 0 1px 4px rgba(44, 110, 73, 0.28) !important;
}}

/* Unified Sand-Ivory Navigation Tab Tray */
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-nav-tray-marker),
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-nav-tray-marker) {{
  background: #F1EBE0 !important;
  border: 1px solid #DFD7C8 !important;
  border-radius: 14px !important;
  width: 100% !important;
  max-width: 100% !important;
  box-sizing: border-box !important;
  padding: 6px 8px !important;
  box-shadow: inset 0 1px 2px rgba(31, 36, 33, 0.03) !important;
  margin: 0 0 16px 0 !important;
  gap: 0 !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-nav-tray-marker) div[data-testid="stHorizontalBlock"],
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-nav-tray-marker) div[data-testid="stHorizontalBlock"] {{
  width: 100% !important;
  gap: 6px !important;
  margin: 0 !important;
  padding: 0 !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-nav-tray-marker) div[data-testid="stColumn"],
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-nav-tray-marker) div[data-testid="stColumn"] {{
  flex: 1 1 0% !important;
  min-width: 0 !important;
  width: auto !important;
  padding: 0 !important;
  margin: 0 !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-nav-tray-marker) button,
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-nav-tray-marker) button {{
  min-height: 38px !important;
  height: 38px !important;
  border-radius: 10px !important;
  font-size: 0.92rem !important;
  font-weight: 600 !important;
  border: none !important;
  box-shadow: none !important;
  transition: background 0.15s ease, color 0.15s ease !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-nav-tray-marker) button[kind="secondary"],
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-nav-tray-marker) button[kind="secondary"] {{
  background: transparent !important;
  color: #3D3831 !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-nav-tray-marker) button[kind="secondary"]:hover,
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-nav-tray-marker) button[kind="secondary"]:hover {{
  background: rgba(255, 253, 249, 0.72) !important;
  color: #1F2421 !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-nav-tray-marker) button[kind="primary"],
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-nav-tray-marker) button[kind="primary"] {{
  background: #2C6E49 !important;
  color: #FFFFFF !important;
  font-weight: 700 !important;
  box-shadow: 0 2px 8px rgba(44, 110, 73, 0.28) !important;
}}

/* v5.0 Charts 2.5D Toolbar & 7-Column Swing Ledger */
.sr-seg-marker, .sr-ledger-hdr-marker, .sr-ledger-row-marker, .sr-ledger-buy-marker, .sr-v50-card-marker {{ display: none !important; }}
div[data-testid="stElementContainer"]:has(.sr-seg-marker),
div[data-testid="element-container"]:has(.sr-seg-marker),
div[data-testid="stElementContainer"]:has(.sr-v50-card-marker),
div[data-testid="element-container"]:has(.sr-v50-card-marker) {{
  display: none !important; height: 0 !important; margin: 0 !important; padding: 0 !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-v50-card-marker),
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-v50-card-marker) {{
  background: #FFFDF9 !important;
  border: 1px solid #E2D9C9 !important;
  border-radius: 16px !important;
  padding: 16px 20px !important;
  box-shadow: 0 3px 14px rgba(31, 36, 33, 0.04) !important;
  margin-bottom: 14px !important;
  width: 100% !important;
  box-sizing: border-box !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-seg-marker),
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-seg-marker) {{
  background: #F4EFE6 !important;
  border: 1px solid #DFD7C8 !important;
  border-radius: 11px !important;
  padding: 3px !important;
  gap: 0 !important;
  margin: 0 !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-seg-marker) div[data-testid="stHorizontalBlock"],
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-seg-marker) div[data-testid="stHorizontalBlock"] {{
  gap: 3px !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-seg-marker) button,
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-seg-marker) button {{
  min-height: 32px !important;
  height: 32px !important;
  border-radius: 8px !important;
  font-size: 12.5px !important;
  font-weight: 700 !important;
  border: none !important;
  box-shadow: none !important;
  padding: 0 8px !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-seg-marker) button[kind="secondary"],
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-seg-marker) button[kind="secondary"] {{
  background: transparent !important; color: #554F46 !important;
}}
div[data-testid="stVerticalBlock"]:has(> div[data-testid="stElementContainer"] .sr-seg-marker) button[kind="primary"],
div[data-testid="stVerticalBlock"]:has(> div[data-testid="element-container"] .sr-seg-marker) button[kind="primary"] {{
  background: #2C6E49 !important; color: #FFFFFF !important;
}}
.sr-ledger-thead {{
  display: grid;
  grid-template-columns: 2.35fr 1.15fr 1.15fr 0.95fr 1.25fr 0.95fr 0.85fr 0.85fr;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  font-size: 12px;
  font-weight: 700;
  color: #554F46;
  border-bottom: 1.5px solid #DFD7C8;
  background: #FAF7F1;
  border-radius: 10px 10px 0 0;
}}
.sr-ledger-thead .r {{ text-align: right; }}
.sr-ledger-thead .c {{ text-align: center; }}
.sr-ledger-row {{
  display: grid;
  grid-template-columns: 2.35fr 1.15fr 1.15fr 0.95fr 1.25fr 0.95fr 0.85fr;
  align-items: center;
  gap: 8px;
  padding: 10px 10px 10px 12px;
  border-bottom: 1px solid #EDE6D9;
  font-size: 13px;
  color: #1F2421;
  font-variant-numeric: tabular-nums;
}}
.sr-ledger-row-buy {{
  border-left: 3px solid #2C6E49;
  background: #F2F8F4;
  border-radius: 4px 0 0 4px;
}}
.sr-ledger-name {{ font-size: 13.5px; font-weight: 700; color: #1F2421; line-height: 1.25; }}
.sr-ledger-sec {{ font-size: 11.5px; color: #6B655B; margin-top: 1px; }}
.sr-ledger-warn {{ display: inline-block; width: 7px; height: 7px; border-radius: 50%; background: #B38A2E; margin-left: 5px; vertical-align: middle; }}
.sr-ledger-pill {{ display: inline-flex; align-items: center; justify-content: center; padding: 3px 9px; border-radius: 999px; font-size: 11.5px; font-weight: 700; white-space: nowrap; }}
.sr-ledger-dd-bar {{ width: 100%; height: 5px; border-radius: 999px; background: #EDE6D9; overflow: hidden; margin-top: 4px; }}
.sr-ledger-dd-fill {{ height: 100%; border-radius: 999px; background: #9E3E2E; }}
.sr-ledger-num {{ text-align: right; font-weight: 600; white-space: nowrap; }}
.sr-ledger-ctr {{ text-align: center; }}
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


def pill_html(label: str) -> str:
    fg = DECISION_COLORS.get(label, TEXT_MUTED)
    bg = DECISION_BG.get(label, "#EFECE6")
    return f'<span class="sr-pill" style="color:{fg};background:{bg};">{html.escape(label)}</span>'


def humanize_reason(reason: Any, max_orders_per_day: Any = None) -> str:
    """기술적 판정 사유 문자열을 읽기 쉬운 한국어 문구로 변환합니다."""
    raw = str(reason or "").strip()
    if not raw:
        return "-"
    lower = raw.lower()
    cap_txt = f"({int(max_orders_per_day)}건)" if max_orders_per_day not in (None, "") else ""
    if "short_history" in lower or "상장 단기" in raw:
        return "상장 기간이 짧아 낙폭 계산에서 제외"
    if "daily_cap" in lower or "cap" in lower or "상한" in raw or "한도" in raw:
        return f"일일 상한{cap_txt} 초과로 보류"
    if "blocked" in lower or "제외" in raw or "금지" in raw:
        return "규칙 조건에 따라 제외"
    if "미충족" in raw or "not met" in lower or "skip" in lower or "기준 미달" in raw or "관망" in raw:
        return "기준 미충족"
    # e.g., "52주낙폭<=-15.0%" or "drawdown_52w_pct <= -15.0%"
    import re as _re
    m = _re.search(r"(-?\d+(?:\.\d+)?)\s*%", raw)
    if m and ("<=" in raw or "<" in raw or "충족" in raw or "pass" in lower or "plan_buy" in lower or "buy" in lower or "drawdown" in lower or "낙폭" in raw):
        num = float(m.group(1))
        num_txt = f"{num:.0f}%" if num.is_integer() else f"{num:.1f}%"
        return f"{num_txt} 기준 충족"
    clean = (
        raw.replace("drawdown_52w_pct", "52주 낙폭")
        .replace("short_history", "상장 단기")
        .replace("PLAN_BUY", "매수 검토")
        .replace("CAPPED", "한도 보류")
        .replace("BLOCKED", "제외")
        .replace("SKIP", "관망")
        .replace("<=", " 이하 ")
    )
    return clean


def build_preset_cards_html(presets: list[dict[str, Any]]) -> str:
    """보수형 / 기본형 / 적극형 3단 벤토 비교 카드를 생성합니다."""
    if not presets:
        return ""
    cards = []
    for p in presets:
        if not isinstance(p, dict):
            continue
        p_code = str(p.get("preset", "")).strip()
        p_name = PRESET_KO.get(p_code, str(p.get("label_ko") or p_code))
        dd_lim = p.get("max_drawdown_52w_pct")
        dd_txt = f"{float(dd_lim):.1f}%" if dd_lim is not None and pd.notna(dd_lim) else "-"
        cap_val = p.get("max_orders_per_day")
        cap_txt = f"{int(cap_val)}건" if cap_val is not None and pd.notna(cap_val) else "-"
        buy_cnt = int(p.get("plan_buy_count") or 0)
        cap_cnt = int(p.get("capped_count") or 0)
        skip_cnt = int(p.get("skip_count") or 0)
        blk_cnt = int(p.get("blocked_count") or 0)
        buy_syms = [str(s).strip().upper() for s in (p.get("plan_buy_symbols") or []) if s]
        chips = "".join(f'<span class="sr-chip">{ko_span(s)}</span>' for s in buy_syms) if buy_syms else '<span class="sr-muted">해당 종목 없음</span>'
        accent = BRONZE_AMBER if p_code == "conservative" else (FOREST_GREEN if p_code == "baseline" else "#1F3A5F")
        cards.append(
            f'<div class="sr-preset-card" style="border-top:3px solid {accent};">'
            f'<div class="sr-preset-head"><span class="sr-preset-name">{html.escape(p_name)}</span><span class="sr-pill" style="color:{DECISION_COLORS["매수 검토"]};background:{DECISION_BG["매수 검토"]};">매수 검토</span></div>'
            f'<div class="sr-preset-count" style="color:{accent};">{buy_cnt}건</div>'
            f'<div class="sr-preset-meta">'
            f'<span>낙폭 기준 <b>{dd_txt}</b></span>'
            f'<span>일일 상한 <b>{cap_txt}</b></span>'
            f'<span>한도 보류 <b>{cap_cnt}건</b></span>'
            f'<span>관망/제외 <b>{skip_cnt + blk_cnt}건</b></span>'
            f'</div>'
            f'<div class="sr-preset-chips" style="display:flex;flex-wrap:nowrap;overflow:hidden;gap:4px;">{chips}</div>'
            f'</div>'
        )
    return f'<div class="sr-preset-grid">{"".join(cards)}</div>'


def build_swing_eval_table_html(plan: dict[str, Any], currency: str, usd_krw: float | None) -> str:
    """스윙 종목별 점검 결과 Warm Ivory HTML 벤토 테이블 (티커 숨김, 호버 표시)."""
    evals = [r for r in (plan.get("evaluations", []) or []) if isinstance(r, dict)]
    if not evals:
        return '<div class="sr-bento"><div class="sr-muted">표시할 스윙 점검 내역이 없습니다.</div></div>'
    max_cap = plan.get("max_orders_per_day")
    order_rank = {"매수 검토": 0, "한도 보류": 1, "관망": 2, "제외": 3}
    rows_data = []
    for r in evals:
        sym = str(r.get("symbol", "")).strip().upper()
        label = DECISION_KO.get(str(r.get("decision", "")).upper(), "관망")
        dd = r.get("drawdown_52w_pct")
        dd_num = float(dd) if dd is not None and pd.notna(dd) else None
        rows_data.append((order_rank.get(label, 9), dd_num if dd_num is not None else 999.0, sym, label, r.get("close"), dd_num, r.get("reason")))
    rows_data.sort(key=lambda x: (x[0], x[1]))

    price_hdr = "현재가 (원)" if (currency == "KRW" and usd_krw) else "현재가 ($)"
    body = []
    for _, _, sym, label, close_val, dd_num, reason_raw in rows_data:
        p_txt = html.escape(format_price(close_val, currency, usd_krw))
        dd_cls = ' class="num sr-dd-deep"' if (dd_num is not None and dd_num <= -25.0) else ' class="num"'
        dd_txt = f"{dd_num:.2f}%" if dd_num is not None else "-"
        r_txt = html.escape(humanize_reason(reason_raw, max_cap))
        body.append(
            f'<tr>'
            f'<td>{ko_span(sym, bold=True)}</td>'
            f'<td class="ctr">{pill_html(label)}</td>'
            f'<td class="num">{p_txt}</td>'
            f'<td{dd_cls}>{dd_txt}</td>'
            f'<td style="color:{TEXT_MUTED};">{r_txt}</td>'
            f'</tr>'
        )
    return (
        f'<div class="sr-table-card"><table class="sr-table">'
        f'<thead><tr><th>종목</th><th class="ctr">판정</th><th class="num">{price_hdr}</th><th class="num">52주 낙폭</th><th>사유</th></tr></thead>'
        f'<tbody>{"".join(body)}</tbody>'
        f'</table></div>'
    )


def build_rule_matrix_table_html(matrix: list[dict[str, Any]], currency: str, usd_krw: float | None) -> str:
    """전략 규칙 비교 매트릭스 Warm Ivory HTML 벤토 테이블 (컬러 배지 표시)."""
    rows = [r for r in matrix if isinstance(r, dict)]
    if not rows:
        return ""
    price_hdr = "현재가 (원)" if (currency == "KRW" and usd_krw) else "현재가 ($)"
    body = []
    for r in rows:
        sym = str(r.get("symbol", "")).strip().upper()
        p_txt = html.escape(format_price(r.get("close"), currency, usd_krw))
        dd = r.get("drawdown_52w_pct")
        dd_num = float(dd) if dd is not None and pd.notna(dd) else None
        dd_txt = f"{dd_num:.2f}%" if dd_num is not None else "-"
        dd_cls = ' class="num sr-dd-deep"' if (dd_num is not None and dd_num <= -25.0) else ' class="num"'
        st_ko = HISTORY_KO.get(str(r.get("history_status", "")).lower(), "정상")
        c_ko = DECISION_KO.get(str(r.get("conservative_decision", "")).upper(), "관망")
        b_ko = DECISION_KO.get(str(r.get("baseline_decision", "")).upper(), "관망")
        bal_raw = r.get("balanced_decision")
        if bal_raw:
            bal_ko = DECISION_KO.get(str(bal_raw).upper(), "관망")
        elif dd_num is not None:
            bal_ko = "매수 검토" if dd_num <= -12.5 else "관망"
        else:
            bal_ko = "데이터 부족"
        a_ko = DECISION_KO.get(str(r.get("active_decision", "")).upper(), "관망")
        body.append(
            f'<tr>'
            f'<td>{ko_span(sym, bold=True)}</td>'
            f'<td class="num">{p_txt}</td>'
            f'<td{dd_cls}>{dd_txt}</td>'
            f'<td class="ctr" style="color:{TEXT_MUTED};">{html.escape(st_ko)}</td>'
            f'<td class="ctr">{pill_html(c_ko)}</td>'
            f'<td class="ctr">{pill_html(b_ko)}</td>'
            f'<td class="ctr">{pill_html(bal_ko)}</td>'
            f'<td class="ctr">{pill_html(a_ko)}</td>'
            f'</tr>'
        )
    return (
        f'<div class="sr-table-card"><table class="sr-table">'
        f'<thead><tr><th>종목</th><th class="num">{price_hdr}</th><th class="num">52주 낙폭</th><th class="ctr">상태</th><th class="ctr">보수형</th><th class="ctr">기본형</th><th class="ctr">균형형</th><th class="ctr">적극형</th></tr></thead>'
        f'<tbody>{"".join(body)}</tbody>'
        f'</table></div>'
    )


def build_filings_table_html(op_df: pd.DataFrame) -> str:
    """주요 공시 Warm Ivory HTML 벤토 테이블 (서식 배지, 숲색 열기 링크)."""
    if op_df is None or op_df.empty:
        return '<div class="sr-bento"><div class="sr-muted">표시할 개별 기업 공시가 없습니다.</div></div>'
    body = []
    for _, r in op_df.iterrows():
        sym = str(r.get("symbol", "")).strip().upper()
        kind = html.escape(ENTITY_KO.get(str(r.get("entity_type", "")), "기업"))
        form = html.escape(str(r.get("form", "")))
        fdate = html.escape(str(r.get("filing_date", "")))
        url = str(r.get("sec_url", "") or "").strip()
        link = f'<a class="sr-brief-link" href="{html.escape(url)}" target="_blank" rel="noopener">열기</a>' if url.startswith("http") else "-"
        body.append(
            f'<tr>'
            f'<td>{ko_span(sym, bold=True)}</td>'
            f'<td class="ctr" style="color:{TEXT_MUTED};">{kind}</td>'
            f'<td class="ctr"><span class="sr-form-badge">{form}</span></td>'
            f'<td class="ctr" style="color:{TEXT_MUTED};">{fdate}</td>'
            f'<td class="ctr">{link}</td>'
            f'</tr>'
        )
    return (
        f'<div class="sr-table-card"><table class="sr-table">'
        f'<thead><tr><th>종목</th><th class="ctr">구분</th><th class="ctr">서식</th><th class="ctr">제출일</th><th class="ctr">원문</th></tr></thead>'
        f'<tbody>{"".join(body)}</tbody>'
        f'</table></div>'
    )


def build_full_indicators_table_html(sub: pd.DataFrame, currency: str, usd_krw: float | None, sort_by: str) -> str:
    """스윙 전체 종목 지표표(민식이의 100) Warm Ivory HTML 벤토 테이블."""
    if sub is None or sub.empty:
        return '<div class="sr-bento"><div class="sr-muted">지표 자료가 없습니다.</div></div>'
    df = sub.copy()
    df["_ko_name"] = df["symbol"].map(ko_name)
    if sort_by == "20일 변동성 순" and "vol_20d_ann_pct" in df.columns:
        df = df.sort_values("vol_20d_ann_pct", ascending=False, na_position="last")
    elif sort_by == "일간 수익률 순" and "daily_return_pct" in df.columns:
        df = df.sort_values("daily_return_pct", ascending=False, na_position="last")
    elif sort_by == "종목명 순":
        df = df.sort_values("_ko_name", ascending=True)
    else:
        if "drawdown_52w_pct" in df.columns:
            df = df.sort_values("drawdown_52w_pct", ascending=True, na_position="last")

    price_hdr = "현재가 (원)" if (currency == "KRW" and usd_krw) else "현재가 ($)"
    body = []
    for _, r in df.iterrows():
        sym = str(r.get("symbol", "")).strip().upper()
        grp = html.escape(str(r.get("group", "")))
        decision = str(r.get("판정", "관망"))
        p_txt = html.escape(format_price(r.get("close"), currency, usd_krw))

        ret = r.get("daily_return_pct")
        if ret is not None and pd.notna(ret):
            rv = float(ret)
            ret_cls = "num sr-pos" if rv > 0 else ("num sr-neg" if rv < 0 else "num")
            ret_txt = f"{rv:+.2f}%"
        else:
            ret_cls, ret_txt = "num", "-"

        vol = r.get("vol_20d_ann_pct")
        vol_txt = f"{float(vol):.2f}%" if vol is not None and pd.notna(vol) else "-"

        vr = r.get("vol_ratio_20d")
        vr_txt = f"{float(vr):.2f}배" if vr is not None and pd.notna(vr) else "-"

        dd = r.get("drawdown_52w_pct")
        if dd is not None and pd.notna(dd):
            dv = float(dd)
            dd_cls = "num sr-dd-deep" if dv <= -25.0 else "num"
            dd_txt = f"{dv:.2f}%"
        else:
            dd_cls, dd_txt = "num", "-"

        st_txt = html.escape(str(r.get("상태", "정상")))
        body.append(
            f'<tr>'
            f'<td>{ko_span(sym, bold=True)}</td>'
            f'<td class="ctr" style="color:{TEXT_MUTED};">{grp}</td>'
            f'<td class="ctr">{pill_html(decision)}</td>'
            f'<td class="num">{p_txt}</td>'
            f'<td class="{ret_cls}">{ret_txt}</td>'
            f'<td class="num">{vol_txt}</td>'
            f'<td class="num">{vr_txt}</td>'
            f'<td class="{dd_cls}">{dd_txt}</td>'
            f'<td class="ctr" style="color:{TEXT_MUTED};">{st_txt}</td>'
            f'</tr>'
        )
    return (
        f'<div class="sr-table-card"><table class="sr-table">'
        f'<thead><tr><th>종목</th><th class="ctr">구분</th><th class="ctr">판정</th><th class="num">{price_hdr}</th><th class="num">일간 수익률</th><th class="num">20일 변동성</th><th class="num">거래량 비율</th><th class="num">52주 낙폭</th><th class="ctr">상태</th></tr></thead>'
        f'<tbody>{"".join(body)}</tbody>'
        f'</table></div>'
    )


def format_price(usd_price: float | None, currency: str, usd_krw: float | None) -> str:
    val = _num(usd_price)
    if val is None:
        return "-"
    fx = _num(usd_krw)
    if currency == "KRW" and fx is not None and fx > 0:
        krw_val = round(val * fx, -1)
        return f"{krw_val:,.0f}원"
    return f"${val:,.2f}"


def convert_price(usd_price: float | None, currency: str, usd_krw: float | None) -> float | None:
    val = _num(usd_price)
    if val is None:
        return None
    fx = _num(usd_krw)
    if currency == "KRW" and fx is not None and fx > 0:
        return round(val * fx, -1)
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


def _extract_default_drawdown_threshold(raw_plan: dict[str, Any] | None, rule_comp: dict[str, Any] | None) -> float:
    """활성 스윙 규칙(기본형)의 52주 낙폭 기준치를 추출합니다 (기본 -15.0%)."""
    for src_obj in (raw_plan, rule_comp):
        if not isinstance(src_obj, dict):
            continue
        for key in ("drawdown_threshold_pct", "entry_drawdown_pct", "buy_drawdown_pct"):
            val = src_obj.get(key)
            if val is not None:
                try:
                    num = float(val)
                    return num if num < 0 else -num
                except (TypeError, ValueError):
                    pass
        rules = src_obj.get("rules")
        if isinstance(rules, dict):
            for key in ("drawdown_threshold_pct", "entry_drawdown_pct"):
                val = rules.get(key)
                if val is not None:
                    try:
                        num = float(val)
                        return num if num < 0 else -num
                    except (TypeError, ValueError):
                        pass
    return -15.0


def complete_swing_plan(
    indicators_df: pd.DataFrame | None,
    swing_list: list[dict[str, str]],
    raw_plan: dict[str, Any] | None,
    rule_comp: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """paper_sim 결과에 누락된 신규 스윙 종목을 기본형 규칙으로 자동 평가해 대량 '미평가'를 제거합니다."""
    base_plan: dict[str, Any] = dict(raw_plan) if isinstance(raw_plan, dict) else {}
    existing_evals = [
        dict(r) for r in (base_plan.get("evaluations") or [])
        if isinstance(r, dict) and r.get("symbol")
    ]
    eval_by_sym: dict[str, dict[str, Any]] = {}
    for r in existing_evals:
        sym = str(r["symbol"]).strip().upper()
        r["symbol"] = sym
        eval_by_sym[sym] = r

    if indicators_df is None or indicators_df.empty or "symbol" not in indicators_df.columns:
        base_plan["evaluations"] = existing_evals
        return base_plan

    swing_syms = {str(x.get("symbol", "")).strip().upper() for x in swing_list if x.get("symbol")}
    dd_threshold = _extract_default_drawdown_threshold(base_plan, rule_comp)

    # 최대 매수 검토 한도: 원본 계획에 값이 있으면 사용, 없으면 기존 매수 검토 건수 이상(기본 5)
    existing_buy_cnt = sum(1 for r in eval_by_sym.values() if str(r.get("decision", "")).upper() == "PLAN_BUY")
    max_buy_cap = None
    for key in ("max_positions", "max_open_positions", "max_swing_positions", "max_buy_count"):
        if base_plan.get(key) is not None:
            try:
                max_buy_cap = int(base_plan[key])
                break
            except (TypeError, ValueError):
                pass
    if max_buy_cap is None or max_buy_cap < existing_buy_cnt:
        max_buy_cap = max(existing_buy_cnt, 5)

    # indicators_df에서 누락된 스윙 종목 수집
    ind = indicators_df.copy()
    ind["symbol"] = ind["symbol"].astype(str).str.strip().str.upper()
    missing_rows: list[dict[str, Any]] = []
    for _, row in ind.iterrows():
        sym = str(row.get("symbol") or "").strip().upper()
        if not sym or sym not in swing_syms or sym in eval_by_sym:
            continue
        dd_raw = row.get("drawdown_52w_pct")
        close_raw = row.get("close")
        dd_val = pd.to_numeric(dd_raw, errors="coerce") if dd_raw is not None else float("nan")
        close_val = pd.to_numeric(close_raw, errors="coerce") if close_raw is not None else float("nan")
        missing_rows.append({
            "symbol": sym,
            "drawdown_52w_pct": None if pd.isna(dd_val) else float(dd_val),
            "close": None if pd.isna(close_val) else float(close_val),
        })

    # 낙폭이 깊은 순으로 우선 배정 (매수 검토 -> 한도 보류 -> 관망 -> 데이터 부족)
    missing_rows.sort(key=lambda r: (r["drawdown_52w_pct"] is None, r["drawdown_52w_pct"] if r["drawdown_52w_pct"] is not None else 999.0))
    buy_used = existing_buy_cnt
    auto_added = 0
    for mr in missing_rows:
        sym = mr["symbol"]
        dd = mr["drawdown_52w_pct"]
        if dd is None:
            code = "NO_DATA"
            reason = "52주 낙폭 지표 데이터 부족"
        elif dd <= dd_threshold:
            if buy_used < max_buy_cap:
                code = "PLAN_BUY"
                reason = f"기본형 기준 충족 (52주 {dd:.1f}% ≤ {dd_threshold:.0f}%)"
                buy_used += 1
            else:
                code = "CAPPED"
                reason = f"기본형 기준 충족 · 동시 한도 보류 (52주 {dd:.1f}%)"
        else:
            code = "SKIP"
            reason = f"기본형 기준 미충족 (52주 {dd:.1f}% > {dd_threshold:.0f}%)"
        eval_by_sym[sym] = {
            "symbol": sym,
            "decision": code,
            "drawdown_52w_pct": dd,
            "close": mr["close"],
            "reason": reason,
            "source": "auto_fallback_baseline",
        }
        auto_added += 1

    # 기존 순서 유지 후 신규 평가 항목을 낙폭 순으로 덧붙임
    final_evals = list(existing_evals)
    existing_set = {r["symbol"] for r in existing_evals}
    for mr in missing_rows:
        if mr["symbol"] not in existing_set:
            final_evals.append(eval_by_sym[mr["symbol"]])

    base_plan["evaluations"] = final_evals
    base_plan["auto_evaluated_count"] = auto_added
    return base_plan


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
    research_path, _ = resolve_data_file("research_snapshot.json", root)

    snapshot_meta = load_json_safe(meta_path)
    last_run = load_json_safe(run_path)
    raw_ind = load_csv_safe(ind_path)
    paper_plan = load_json_safe(plan_path)
    rule_comp = load_json_safe(rule_path)
    filings_df = load_csv_safe(filings_path)
    research_snapshot = load_json_safe(research_path) or {}
    ohlcv_df, bars_src = load_ohlcv_with_fallback(root)
    umbrella_map = load_umbrella_map(root)

    usd_krw, fx_src = get_usd_krw_rate(snapshot_meta, allow_network=allow_fx_network)
    paper_plan = complete_swing_plan(raw_ind, swing_list, paper_plan, rule_comp)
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
        "research_snapshot": research_snapshot,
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
                rows.append({"symbol": x["symbol"], "name_ko": ko_name(x["symbol"]), "group": "스윙 실험", "role": x["role"], "판정": dec_map.get(x["symbol"], "데이터 부족")})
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
    df["판정"] = df["symbol"].map(lambda s: dec_map.get(s, "코어" if s in core_set else "데이터 부족"))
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



RADAR_SVG_ICON = '<svg width="33" height="33" viewBox="0 0 28 28" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true"><circle cx="14" cy="14" r="11" stroke="#FFFFFF" stroke-width="1.7" opacity="0.48"/><circle cx="14" cy="14" r="6.8" stroke="#FFFFFF" stroke-width="1.7" opacity="0.78"/><circle cx="14" cy="14" r="2.1" fill="#FFFFFF"/><path d="M14 14L21.4 7.4" stroke="#FFFFFF" stroke-width="2.1" stroke-linecap="round"/><circle cx="19.6" cy="9.0" r="1.9" fill="#FFFFFF"/></svg>'


def count_collected_swing(bundle: dict[str, Any]) -> int:
    """현재 스냅샷(indicators_df)에 실제 수집된 스윙 종목 수를 반환합니다."""
    swing_set = set(bundle.get("swing_symbols") or [])
    ind_df = bundle.get("indicators_df")
    if not swing_set or ind_df is None or ind_df.empty or "symbol" not in ind_df.columns:
        return 0
    return int(ind_df["symbol"].astype(str).str.strip().str.upper().isin(swing_set).sum())


def build_masthead_html(bundle: dict[str, Any], subtitle: str = "") -> str:
    """에디토리얼 마스트헤드: 딥 포레스트 모노그램 + EYEBROW + 상태 알약 1개 + 메타 텍스트."""
    meta_line = build_status_pills_html(bundle)
    eyebrow = html.escape(subtitle or "MINSIK 100 · SWING RESEARCH")
    return (
        f'<div class="sr-masthead-v491">'
        f'<span class="sr-radar-badge-v491">{RADAR_SVG_ICON}</span>'
        f'<div class="sr-masthead-text">'
        f'<div class="sr-eyebrow-v491">{eyebrow}</div>'
        f'<div class="sr-brand-title-v491">Stock Radar</div>'
        f'{meta_line}'
        f'</div>'
        f'</div>'
    )


def build_status_pills_html(bundle: dict[str, Any]) -> str:
    meta = bundle["snapshot_meta"] or {}
    last_run = bundle["last_run"] or {}
    ohlcv_df = bundle["ohlcv_df"]

    status_raw = str(last_run.get("overall_status") or "OK").upper()
    status_ko = STATUS_KO.get(status_raw, "정상")
    s_cls = "sr-meta-pill sr-meta-pill-ok" if status_raw == "OK" else ("sr-meta-pill sr-meta-pill-err" if status_raw == "FAILED" else "sr-meta-pill sr-meta-pill-warn")
    status_pill = f'<span class="{s_cls}"><span class="sr-status-dot"></span>{html.escape(status_ko)}</span>'
    meta_parts: list[str] = []

    as_of = str(meta.get("as_of_date") or "").strip()
    if not as_of and not ohlcv_df.empty and "date" in ohlcv_df.columns:
        max_dt = ohlcv_df["date"].max()
        if pd.notna(max_dt):
            as_of = max_dt.strftime("%Y-%m-%d")
    if as_of:
        meta_parts.append(f"기준일 {as_of}")

    updated = str(meta.get("generated_at_kst") or "").strip()
    if not updated and last_run.get("finished_at_utc"):
        raw = str(last_run["finished_at_utc"]).strip().replace("Z", "+00:00")
        try:
            dt_utc = datetime.fromisoformat(raw)
            if dt_utc.tzinfo is None:
                dt_utc = dt_utc.replace(tzinfo=timezone.utc)
            updated = dt_utc.astimezone(KST).strftime("%H:%M KST")
        except ValueError:
            updated = ""
    if updated:
        parts = updated.split()
        upd_short = f"{parts[1]} {parts[2]}" if len(parts) >= 3 and "KST" in parts[2] else updated
        meta_parts.append(f"갱신 {upd_short}")

    usd_krw = _num(bundle.get("usd_krw"))
    if usd_krw is not None and usd_krw > 0:
        meta_parts.append(f"1달러 = {usd_krw:,.0f}원")

    sw_total = len(bundle.get("swing_symbols") or [])
    sw_got = count_collected_swing(bundle)
    sw_txt = f"스윙 {sw_total}종목" if (sw_total > 0 and sw_got >= sw_total) else f"스윙 {sw_got} / {sw_total}종목"
    meta_parts.append(sw_txt)

    src_raw = str(meta.get("source") or "").strip().lower()
    if bundle.get("is_cloud"):
        src_ko = "자동 수집" if src_raw == "github-actions" else ("로컬 수집" if src_raw == "local-windows" else "웹 조회")
    else:
        src_ko = "로컬 조회"
    meta_parts.append(src_ko)

    meta_text = f'<span class="sr-meta-dot-text">{html.escape(" · ".join(meta_parts))}</span>'
    return f'<div class="sr-meta-line-v491">{status_pill}{meta_text}</div>'


def _insight_banner(text_html: str) -> str:
    return f'<div class="sr-insight-banner"><span class="sr-insight-tag">요약</span><span>{text_html}</span></div>'


def _guide_html(text: str) -> str:
    return f'<div class="sr-read-guide"><b>보는 법</b> · {html.escape(text)}</div>'


def build_insight_scatter(ind_df: pd.DataFrame, swing_symbols: list[str]) -> str:
    if ind_df.empty or not {"symbol", "drawdown_52w_pct", "vol_20d_ann_pct"}.issubset(ind_df.columns):
        return _insight_banner("위험·낙폭 지표를 불러오지 못했습니다.")
    valid = ind_df[ind_df["drawdown_52w_pct"].notna() & ind_df["vol_20d_ann_pct"].notna()].copy()
    if valid.empty:
        return _insight_banner("표시 가능한 종목이 없습니다.")
    sw_sub = valid[valid["symbol"].isin(swing_symbols)] if swing_symbols else valid
    sw_cnt = int((sw_sub["drawdown_52w_pct"] <= -15.0).sum())
    deep_r = valid.sort_values("drawdown_52w_pct", ascending=True).iloc[0]
    vol_r = valid.sort_values("vol_20d_ann_pct", ascending=False).iloc[0]
    return _insight_banner(
        f'스윙 후보 중 -15% 이하 종목은 <b>{sw_cnt}개</b>이며, 가장 깊은 낙폭은 {ko_span(deep_r["symbol"], bold=True)}({float(deep_r["drawdown_52w_pct"]):.1f}%), 최고 변동성은 {ko_span(vol_r["symbol"], bold=True)}({float(vol_r["vol_20d_ann_pct"]):.1f}%)입니다.'
    )


def build_insight_candle(ohlcv_df: pd.DataFrame, symbol: str, currency: str, usd_krw: float | None) -> str:
    df = ohlcv_df[ohlcv_df["symbol"] == symbol].copy().sort_values("date")
    if df.empty:
        return _insight_banner(f'{ko_span(symbol, bold=True)} 시세 자료가 없습니다.')
    close_usd = float(df["close"].iloc[-1])
    price_txt = html.escape(format_price(close_usd, currency, usd_krw))
    s20 = df["close"].rolling(20, min_periods=20).mean().iloc[-1]
    s50 = df["close"].rolling(50, min_periods=50).mean().iloc[-1]
    if pd.isna(s20):
        trend = "상장 기간이 짧아 이동평균 추세 판정이 제한됩니다."
    elif pd.isna(s50):
        pos = "20일선 위" if close_usd >= float(s20) else "20일선 아래"
        trend = f"{pos} (50일선은 자료 축적 중입니다)"
    elif close_usd < float(s20) and close_usd < float(s50):
        trend = "20일·50일선 아래 — 아직 추세 회복 전"
    elif close_usd >= float(s20) and close_usd < float(s50):
        trend = "20일선 위 · 50일선 아래 — 단기 반등 시도"
    elif close_usd >= float(s20) and close_usd >= float(s50):
        trend = "20일·50일선 위 — 상승 추세 유지"
    else:
        trend = "20일선 아래 · 50일선 위 — 단기 숨 고르기"
    return _insight_banner(f'{ko_span(symbol, bold=True)} 최근 종가 <b>{price_txt}</b> · {trend}')


def build_insight_underwater(ohlcv_df: pd.DataFrame, symbols: list[str], window_ko: str) -> str:
    if not symbols or ohlcv_df.empty:
        return _insight_banner("종목을 선택하면 낙폭 요약을 계산합니다.")
    sym = symbols[0]
    s_df = ohlcv_df[ohlcv_df["symbol"] == sym].sort_values("date").copy()
    if s_df.empty:
        return _insight_banner(f'{ko_span(sym, bold=True)} 시세 자료가 없습니다.')
    s_df["dd_pct"] = ((s_df["close"] / s_df["close"].cummax()) - 1.0) * 100.0
    s_df = slice_by_lookback(s_df, window_ko)
    if s_df.empty:
        return _insight_banner("선택 기간 자료가 없습니다.")
    cur_dd = float(s_df["dd_pct"].iloc[-1])
    avg_dd = float(s_df["dd_pct"].mean())
    min_dd = float(s_df["dd_pct"].min())
    rel = "평균보다 깊은 구간" if cur_dd < avg_dd - 1.0 else ("평균보다 얕은 구간" if cur_dd > avg_dd + 1.0 else "평균과 비슷한 수준")
    return _insight_banner(
        f'{ko_span(sym, bold=True)} 현재 낙폭 <b>{cur_dd:.1f}%</b> · {html.escape(window_ko)} 평균 <b>{avg_dd:.1f}%</b>({rel}), 기간 최저 <b>{min_dd:.1f}%</b>입니다.'
    )


def build_insight_correlation(ohlcv_df: pd.DataFrame, symbols: list[str]) -> str:
    sub = ohlcv_df[ohlcv_df["symbol"].isin(symbols)].copy()
    if sub.empty:
        return _insight_banner("상관관계를 계산할 자료가 부족합니다.")
    pivot = sub.pivot_table(index="date", columns="symbol", values="close", aggfunc="last").sort_index()
    rets = pivot.pct_change(fill_method=None)
    keep = [c for c in rets.columns if rets[c].notna().sum() >= 5]
    rets = rets[keep]
    if rets.shape[1] < 2:
        return _insight_banner("비교 가능한 종목이 부족합니다.")
    corr = rets.corr()
    pairs: list[tuple[float, str, str]] = []
    cols = list(corr.columns)
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            v = corr.iloc[i, j]
            if pd.notna(v):
                pairs.append((float(v), cols[i], cols[j]))
    if not pairs:
        return _insight_banner("유효한 종목 쌍이 없습니다.")
    pairs.sort(key=lambda x: x[0])
    low_v, l1, l2 = pairs[0]
    high_v, h1, h2 = pairs[-1]
    return _insight_banner(
        f'가장 같이 움직이는 쌍은 {ko_span(h1, bold=True)}·{ko_span(h2, bold=True)}(<b>{high_v:.2f}</b>), 가장 분산 효과가 큰 쌍은 {ko_span(l1, bold=True)}·{ko_span(l2, bold=True)}(<b>{low_v:.2f}</b>)입니다.'
    )


def build_insight_normalized(ohlcv_df: pd.DataFrame, symbols: list[str], window_ko: str) -> str:
    if not symbols or ohlcv_df.empty:
        return _insight_banner("비교할 종목을 선택하세요.")
    sub = slice_by_lookback(ohlcv_df[ohlcv_df["symbol"].isin(symbols)].copy(), window_ko)
    perf: list[tuple[float, str]] = []
    for sym in symbols:
        s_df = sub[sub["symbol"] == sym].sort_values("date")
        if s_df.empty or float(s_df["close"].iloc[0]) <= 0:
            continue
        ret_pct = ((float(s_df["close"].iloc[-1]) / float(s_df["close"].iloc[0])) - 1.0) * 100.0
        perf.append((ret_pct, sym))
    if not perf:
        return _insight_banner("선택 기간 수익률 자료가 없습니다.")
    perf.sort(key=lambda x: x[0], reverse=True)
    lead_v, lead_s = perf[0]
    lag_v, lag_s = perf[-1]
    if len(perf) == 1:
        return _insight_banner(f'{html.escape(window_ko)} 기준 {ko_span(lead_s, bold=True)} 수익률은 <b>{lead_v:+.1f}%</b>입니다.')
    return _insight_banner(
        f'{html.escape(window_ko)} 기준 최강자는 {ko_span(lead_s, bold=True)}(<b>{lead_v:+.1f}%</b>), 가장 부진한 종목은 {ko_span(lag_s, bold=True)}(<b>{lag_v:+.1f}%</b>)입니다.'
    )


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
    short_note = f'<div class="sr-muted" style="margin-top:6px;font-size:13px;">상장 단기 종목({",&#160;".join(ko_span(s) for s in short_syms)}) 제외</div>' if short_syms else ""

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
        joined = ",&#160;".join(buckets[k])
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
                rows.append(f'<div class="sr-mini-row"><span>{ko_span(r["symbol"], bold=True)} · {form} <span style="color:{TEXT_MUTED};font-size:13px;">({kind}, {fdate})</span></span>{link}</div>')
            filing_body = "".join(rows)
    filings_html = f'<div class="sr-mini-sub">최근 주요 공시</div><div class="sr-mini-card" style="margin-top:6px;padding-bottom:14px;margin-bottom:8px;">{filing_body}</div>'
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
    fig.update_xaxes(range=[min_val * 1.25, 0], ticksuffix="%", showgrid=True, gridcolor="#EAE3D7", zeroline=True, zerolinecolor="#D8CFC0", tickfont=dict(size=12, color=TEXT_MUTED))
    fig.update_yaxes(showgrid=False, tickfont=dict(size=13, color=INK_CHARCOAL))
    return _apply_layout(fig, height=295, margin=dict(l=122, r=46, t=10, b=28), transparent=False)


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
        z=corr.values, x=labels, y=labels, zmin=-0.6, zmax=0.9, zmid=0.0,
        colorscale=[[0.0, "#1B5E3C"], [0.4, "#FFFDF9"], [1.0, "#B5432A"]],
        xgap=1, ygap=1,
        colorbar=dict(title="상관계수", thickness=14, len=0.88),
        hovertemplate="%{y} vs %{x}<br>상관계수: %{z:.2f}<extra></extra>",
    )
    if n <= 14:
        hm_kw["text"] = corr.values
        hm_kw["texttemplate"] = "%{text:.2f}"
        hm_kw["textfont"] = dict(size=11, color=INK_CHARCOAL)
    fig = go.Figure(data=go.Heatmap(**hm_kw))
    fig.update_yaxes(autorange="reversed", tickfont=dict(size=12, color=INK_CHARCOAL))
    fig.update_xaxes(tickangle=-35, tickfont=dict(size=12, color=INK_CHARCOAL))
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
    if is_single and not ohlcv_df.empty:
        s_avg_df = ohlcv_df[ohlcv_df["symbol"] == symbols[0]].sort_values("date").copy()
        if not s_avg_df.empty:
            s_avg_df["dd_pct"] = ((s_avg_df["close"] / s_avg_df["close"].cummax()) - 1.0) * 100.0
            s_avg_df = slice_by_lookback(s_avg_df, window_ko)
            if not s_avg_df.empty and s_avg_df["dd_pct"].notna().any():
                avg_dd = float(s_avg_df["dd_pct"].mean())
                fig.add_hline(y=avg_dd, line_dash="dash", line_color=BRONZE_AMBER, line_width=1.4)
                fig.add_annotation(xref="paper", x=0.99, y=avg_dd, yshift=10, xanchor="right", showarrow=False, text=f"평균 낙폭 {avg_dd:.1f}%", font=dict(size=11, color=BRONZE_AMBER))
    fig.add_hline(y=0.0, line_color=BORDER_HAIRLINE, line_width=1)
    fig.update_xaxes(showgrid=True, gridcolor="#ECE6DA")
    fig.update_yaxes(title_text="고점 대비 낙폭 (%)", ticksuffix="%", showgrid=True, gridcolor="#ECE6DA")
    _apply_layout(fig, title=f"낙폭 추이 ({window_ko})", height=460)
    fig.update_layout(hovermode="x unified")
    return fig


# ---------------------------------------------------------------------------
# 탭 렌더링
# ---------------------------------------------------------------------------

def sector_of(symbol: str) -> str:
    return SYMBOL_TO_SECTOR.get(str(symbol or "").strip().upper(), "기타")


def get_swing_top5_drawdown(indicators_df: pd.DataFrame, swing_symbols: list[str]) -> pd.DataFrame:
    if indicators_df is None or indicators_df.empty or not {"symbol", "drawdown_52w_pct"}.issubset(indicators_df.columns):
        return pd.DataFrame()
    sub = indicators_df[indicators_df["symbol"].isin(swing_symbols) & indicators_df["drawdown_52w_pct"].notna()].copy()
    if sub.empty:
        return pd.DataFrame()
    return sub.sort_values("drawdown_52w_pct", ascending=True).head(5).reset_index(drop=True)


def build_swing_home_brief_lines(bundle: dict[str, Any]) -> list[str]:
    """홈(민식이의 100 스윙 전용) 핵심 3줄 요약."""
    lines: list[str] = []
    ind_df = bundle["indicators_df"]
    swing_syms = bundle["swing_symbols"]
    plan = bundle["paper_plan"]

    # 01. 스윙 매수 검토 / 한도 보류 요약 (수집 0종목일 때 과거 파일 오표시 차단)
    sw_got = count_collected_swing(bundle)
    if sw_got == 0:
        lines.append(f"스윙 시세 수집 대기 중입니다. (현재 <b>0 / {len(swing_syms)}종목</b> 수집)")
    elif plan and plan.get("evaluations"):
        buy_syms, cap_syms = [], []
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
                top_buy = ",&#160;".join(ko_span(s) for s in buy_syms[:4])
                more = f" 외 {len(buy_syms) - 4}개" if len(buy_syms) > 4 else ""
                parts.append(f'<b>매수 검토 {len(buy_syms)}건</b>({top_buy}{more})')
            if cap_syms:
                parts.append(f'<b>한도 보류 {len(cap_syms)}건</b>')
            sw_got = count_collected_swing(bundle)
            sw_lbl = f'스윙 {len(swing_syms)}종목' if sw_got >= len(swing_syms) else f'스윙 {sw_got} / {len(swing_syms)}종목'
            lines.append(f'{sw_lbl} 중 {", ".join(parts)}이 포착됐습니다.')
        else:
            sw_got = count_collected_swing(bundle)
            sw_lbl = f"스윙 {len(swing_syms)}종목" if sw_got >= len(swing_syms) else f"스윙 {sw_got} / {len(swing_syms)}종목"
            lines.append(f"현재 {sw_lbl} 중 매수 검토·한도 보류 종목이 없습니다.")
    else:
        lines.append("스윙 점검 자료를 준비 중입니다.")

    # 02. 가장 낙폭이 깊은 섹터
    if not ind_df.empty and {"symbol", "drawdown_52w_pct"}.issubset(ind_df.columns):
        sw = ind_df[ind_df["symbol"].isin(swing_syms) & ind_df["drawdown_52w_pct"].notna()].copy()
        if not sw.empty:
            sw["_sector"] = sw["symbol"].map(sector_of)
            sec_avg = sw.groupby("_sector")["drawdown_52w_pct"].mean().sort_values(ascending=True)
            deep_sec = str(sec_avg.index[0])
            deep_avg = float(sec_avg.iloc[0])
            top1 = sw.sort_values("drawdown_52w_pct", ascending=True).iloc[0]
            lines.append(f'가장 약한 섹터는 <b>{html.escape(deep_sec)}</b>(평균 <b>{deep_avg:.1f}%</b>)이며, 최저 낙폭은 {ko_span(top1["symbol"], bold=True)}(<b>{float(top1["drawdown_52w_pct"]):.1f}%</b>)입니다.')
        else:
            lines.append("스윙 섹터별 낙폭 자료를 계산 중입니다.")
    else:
        lines.append("스윙 섹터별 낙폭 자료를 준비 중입니다.")

    # 03. -15% 이하 후보 수 & 자료 상태
    if not ind_df.empty and {"symbol", "drawdown_52w_pct"}.issubset(ind_df.columns):
        sw = ind_df[ind_df["symbol"].isin(swing_syms) & ind_df["drawdown_52w_pct"].notna()].copy()
        below15 = int((sw["drawdown_52w_pct"] <= -15.0).sum()) if not sw.empty else 0
        sw_got = count_collected_swing(bundle)
        sw_cov = f'수집 {sw_got} / {len(swing_syms)}종목' if sw_got < len(swing_syms) else f'전체 {len(swing_syms)}종목'
        lines.append(f'52주 고점 대비 -15% 이하 조정 중인 스윙 종목은 총 <b>{below15}개</b>({sw_cov})입니다.')
    else:
        lines.append(f'민식이의 100 스윙 모니터링 대상은 총 <b>{len(swing_syms)}종목</b>입니다.')

    return lines[:3]


def build_swing_home_brief_card_html(bundle: dict[str, Any]) -> str:
    lines = build_swing_home_brief_lines(bundle)
    rows = "".join(
        f'<div class="sr-brief-row"><span class="sr-num-dot">{idx:02d}</span><span>{line}</span></div>'
        for idx, line in enumerate(lines, 1)
    )
    return f'<div class="sr-bento"><div class="sr-bento-title"><span>오늘의 스윙 요약 · 민식이의 100</span><span class="sr-bento-sub">종목명 위에 마우스를 올리면 티커가 표시됩니다</span></div>{rows}</div>'


def build_swing_priority_bento_html(bundle: dict[str, Any], currency: str, limit: int = 5) -> str:
    """홈 우측 40% 벤토: 매수 검토 우선순위 TOP 5 (매수 검토 우선 -> 한도 보류)."""
    plan = bundle["paper_plan"]
    usd_krw = bundle.get("usd_krw")
    swing_syms = bundle.get("swing_symbols") or []
    sw_got = count_collected_swing(bundle)
    if sw_got == 0:
        return (
            f'<div class="sr-bento">'
            f'<div class="sr-bento-title"><span>매수 검토 우선순위</span>'
            f'<span class="sr-bento-sub">0 / {len(swing_syms)}종목 수집</span></div>'
            f'<div class="sr-muted">수집된 스윙 시세 자료가 없습니다. 수집 완료 후 자동으로 표시됩니다.</div>'
            f'</div>'
        )
    if not plan or not plan.get("evaluations"):
        return '<div class="sr-bento"><div class="sr-bento-title"><span>매수 검토 우선순위</span></div><div class="sr-muted">스윙 점검 자료가 없습니다.</div></div>'

    picked: list[tuple[int, float, dict[str, Any], str]] = []
    for row in plan.get("evaluations", []) or []:
        if not isinstance(row, dict):
            continue
        code = str(row.get("decision", "")).upper()
        if code in {"PLAN_BUY", "CAPPED"}:
            dd = row.get("drawdown_52w_pct")
            dd_num = float(dd) if dd is not None and pd.notna(dd) else 999.0
            picked.append((0 if code == "PLAN_BUY" else 1, dd_num, row, DECISION_KO[code]))

    if not picked:
        return '<div class="sr-bento"><div class="sr-bento-title"><span>매수 검토 우선순위</span></div><div class="sr-muted">현재 매수 검토·한도 보류 종목이 없습니다.</div></div>'

    picked.sort(key=lambda x: (x[0], x[1]))
    total_cnt = len(picked)
    rows_html = []
    for _, dd_num, row, label in picked[:limit]:
        sym = str(row.get("symbol", "")).strip().upper()
        price_txt = format_price(row.get("close"), currency, usd_krw)
        dd_txt = f"{dd_num:.1f}%" if dd_num < 900 else "-"
        sec_txt = html.escape(sector_of(sym))
        fg = DECISION_COLORS[label]
        bg = DECISION_BG[label]
        rows_html.append(
            f'<div class="sr-swing-row">'
            f'<div><div class="sr-swing-name">{ko_span(sym)} <span style="color:{TEXT_MUTED};font-size:12px;font-weight:500;">· {sec_txt}</span></div>'
            f'<div class="sr-swing-sub">{html.escape(price_txt)} · 52주 {dd_txt}</div></div>'
            f'<span class="sr-pill" style="color:{fg};background:{bg};">{label}</span>'
            f'</div>'
        )
    sub_lbl = f"상위 {min(limit, total_cnt)} / {total_cnt}건"
    return (
        f'<div class="sr-bento">'
        f'<div class="sr-bento-title"><span>매수 검토 우선순위</span><span class="sr-bento-sub">{sub_lbl}</span></div>'
        f'{"".join(rows_html)}'
        f'</div>'
    )


def build_core_summary_table_html(ind_df: pd.DataFrame, core_symbols: list[str], currency: str, usd_krw: float | None) -> str:
    """장기 코어(11종목) 참고 탭 전용 Warm Ivory HTML 벤토 테이블."""
    if ind_df is None or ind_df.empty:
        return '<div class="sr-bento"><div class="sr-muted">장기 코어 지표 자료가 없습니다.</div></div>'
    sub = ind_df[ind_df["symbol"].isin(core_symbols)].copy()
    if sub.empty:
        return '<div class="sr-bento"><div class="sr-muted">표시할 장기 코어 종목이 없습니다.</div></div>'
    if "drawdown_52w_pct" in sub.columns:
        sub = sub.sort_values("drawdown_52w_pct", ascending=True, na_position="last")
    price_hdr = "현재가 (원)" if (currency == "KRW" and usd_krw) else "현재가 ($)"
    body = []
    for _, r in sub.iterrows():
        sym = str(r.get("symbol", "")).strip().upper()
        p_txt = html.escape(format_price(r.get("close"), currency, usd_krw))
        ret = r.get("daily_return_pct")
        ret_cls, ret_txt = ("num sr-pos", f"{float(ret):+.2f}%") if (ret is not None and pd.notna(ret) and float(ret) > 0) else (("num sr-neg", f"{float(ret):+.2f}%") if (ret is not None and pd.notna(ret) and float(ret) < 0) else ("num", "-"))
        vol = r.get("vol_20d_ann_pct")
        vol_txt = f"{float(vol):.2f}%" if vol is not None and pd.notna(vol) else "-"
        dd = r.get("drawdown_52w_pct")
        dd_cls, dd_txt = (("num sr-dd-deep", f"{float(dd):.2f}%") if (dd is not None and pd.notna(dd) and float(dd) <= -25.0) else ("num", f"{float(dd):.2f}%" if dd is not None and pd.notna(dd) else "-"))
        st_txt = html.escape(str(r.get("상태", "정상")))
        body.append(
            f'<tr><td>{ko_span(sym, bold=True)}</td><td class="num">{p_txt}</td><td class="{ret_cls}">{ret_txt}</td><td class="num">{vol_txt}</td><td class="{dd_cls}">{dd_txt}</td><td class="ctr" style="color:{TEXT_MUTED};">{st_txt}</td></tr>'
        )
    return (
        f'<div class="sr-table-card"><table class="sr-table">'
        f'<thead><tr><th>종목</th><th class="num">{price_hdr}</th><th class="num">일간 수익률</th><th class="num">20일 변동성</th><th class="num">52주 낙폭</th><th class="ctr">상태</th></tr></thead>'
        f'<tbody>{"".join(body)}</tbody></table></div>'
    )


def build_swing_full_brief_html(bundle: dict[str, Any], currency: str) -> dict[str, str]:
    """홈 '전체 브리핑 펼치기' 전용 — 100% 민식이의 100 스윙 데이터(장기 코어 완전 제외)."""
    ind_df = bundle["indicators_df"]
    swing_syms = bundle["swing_symbols"]
    swing_set = set(swing_syms)
    usd_krw = bundle.get("usd_krw")
    sub = ind_df[ind_df["symbol"].isin(swing_set)].copy() if (not ind_df.empty and "symbol" in ind_df.columns) else pd.DataFrame()

    # Left card: 52주 낙폭 상위 5 (가격 KRW/USD 동기화)
    dd_html = '<div class="sr-muted">자료 없음</div>'
    if not sub.empty and "drawdown_52w_pct" in sub.columns:
        dd_top = sub[sub["drawdown_52w_pct"].notna()].sort_values("drawdown_52w_pct", ascending=True).head(5)
        if not dd_top.empty:
            dd_html = "".join(
                f'<div class="sr-mini-row"><span>{ko_span(r["symbol"], bold=True)} <span style="color:{TEXT_MUTED};font-size:13.5px;">· {html.escape(format_price(r.get("close"), currency, usd_krw))}</span></span><span class="sr-dd-deep">{float(r["drawdown_52w_pct"]):.1f}%</span></div>'
                for _, r in dd_top.iterrows()
            )
    dd_card = f'<div class="sr-mini-card"><div class="sr-mini-title">52주 낙폭 상위 5</div>{dd_html}</div>'

    # Right card: 20일 변동성 상위 5
    vol_html = '<div class="sr-muted">자료 없음</div>'
    if not sub.empty and "vol_20d_ann_pct" in sub.columns:
        vol_top = sub[sub["vol_20d_ann_pct"].notna()].sort_values("vol_20d_ann_pct", ascending=False).head(5)
        if not vol_top.empty:
            vol_html = "".join(
                f'<div class="sr-mini-row"><span>{ko_span(r["symbol"], bold=True)} <span style="color:{TEXT_MUTED};font-size:13px;">· {html.escape(sector_of(r["symbol"]))}</span></span><span><b>{float(r["vol_20d_ann_pct"]):.1f}%</b></span></div>'
                for _, r in vol_top.iterrows()
            )
    vol_card = f'<div class="sr-mini-card"><div class="sr-mini-title">20일 변동성 상위 5</div>{vol_html}</div>'
    top_grid_html = f'<div class="sr-mini-grid">{dd_card}{vol_card}</div>'

    # 9개 섹터별 낙폭 요약
    sec_tiles = []
    for sec in SECTOR_ORDER:
        if not sub.empty and "drawdown_52w_pct" in sub.columns:
            sec_df = sub[sub["symbol"].map(sector_of) == sec]
            cnt = len(sec_df)
            valid_dd = sec_df["drawdown_52w_pct"].dropna()
            dd_txt = f"{float(valid_dd.mean()):.1f}%" if not valid_dd.empty else "-"
            dd_style = f'color:#9E3824;' if (not valid_dd.empty and float(valid_dd.mean()) <= -15.0) else f'color:{INK_CHARCOAL};'
        else:
            cnt, dd_txt, dd_style = 0, "-", f'color:{TEXT_MUTED};'
        sec_tiles.append(
            f'<div class="sr-sector-tile">'
            f'<div><div class="sr-sector-name">{html.escape(sec)}</div><div class="sr-sector-meta">수집 {cnt}종목</div></div>'
            f'<div class="sr-sector-dd" style="{dd_style}">{dd_txt}</div>'
            f'</div>'
        )
    sector_html = f'<div class="sr-mini-sub">섹터별 평균 낙폭 요약</div><div class="sr-sector-grid">{"".join(sec_tiles)}</div>'

    # 스윙 판정 요약 알약 배지 (최대 5종목 표시 + 외 N건 + 줄바꿈 허용)
    buckets: dict[str, list[str]] = {"매수 검토": [], "한도 보류": [], "제외": []}
    buckets_raw: dict[str, list[str]] = {"매수 검토": [], "한도 보류": [], "제외": []}
    plan = bundle.get("paper_plan")
    if plan and plan.get("evaluations"):
        for row in plan.get("evaluations", []) or []:
            if not isinstance(row, dict):
                continue
            sym = str(row.get("symbol", "")).strip().upper()
            if sym not in swing_set:
                continue
            ko = DECISION_KO.get(str(row.get("decision", "")).upper())
            if ko in buckets and sym:
                buckets[ko].append(ko_span(sym))
                buckets_raw[ko].append(ko_name(sym))
    pill_items = []
    for k in ("매수 검토", "한도 보류", "제외"):
        items = buckets[k]
        raw_names = buckets_raw[k]
        if items:
            shown = ",&#160;".join(items[:5])
            rem = len(items) - 5
            more = f" 외 {rem}건" if rem > 0 else ""
            suffix = f" ({shown}{more})"
            tooltip = html.escape(", ".join(raw_names))
            title_attr = f' title="{tooltip}"'
        else:
            suffix = ""
            title_attr = ""
        pill_items.append(
            f'<span class="sr-pill"{title_attr} '
            f'style="color:{DECISION_COLORS[k]};background:{DECISION_BG[k]};'
            f'white-space:normal;overflow-wrap:anywhere;max-width:100%;line-height:1.5;">'
            f'{k} {len(items)}건{suffix}</span>'
        )
    badges_html = f'<div class="sr-mini-sub">스윙 판정 요약</div><div style="display:flex;flex-wrap:wrap;gap:8px;margin:4px 0 12px 0;">{"".join(pill_items)}</div>'

    # 최근 주요 공시 (스윙 종목 전용, 숲색 열기 링크, 넉넉한 하단 여백)
    filing_body = '<div class="sr-muted">최근 공시 없음</div>'
    fdf_raw = bundle.get("filings_df")
    umb_map = bundle.get("umbrella_map") or {}
    if fdf_raw is not None and not fdf_raw.empty:
        fdf = fdf_raw.copy()
        fdf["symbol"] = fdf["symbol"].astype(str).str.strip().str.upper() if "symbol" in fdf.columns else ""
        fdf = fdf[fdf["symbol"].isin(swing_set)].copy()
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
                rows.append(f'<div class="sr-mini-row"><span>{ko_span(r["symbol"], bold=True)} · <span class="sr-form-badge">{form}</span> <span style="color:{TEXT_MUTED};font-size:13px;">({kind}, {fdate})</span></span>{link}</div>')
            filing_body = "".join(rows)
    filings_html = f'<div class="sr-mini-sub">최근 주요 공시</div><div class="sr-mini-card" style="margin-top:6px;padding-bottom:14px;margin-bottom:8px;">{filing_body}</div>'
    return {
        "top_grid_html": top_grid_html,
        "sector_html": sector_html,
        "badges_html": badges_html,
        "filings_html": filings_html,
    }


def render_home_tab(bundle: dict[str, Any], currency: str) -> None:
    """100% Swing-First 홈: 오늘의 스윙 요약 + 전체 브리핑 펼치기 + 하단 60:40 벤토."""
    sw_total = len(bundle["swing_symbols"])
    sw_got = count_collected_swing(bundle)
    if 0 < sw_got < sw_total:
        st.markdown(
            f'<div class="sr-partial-note">현재 <b>{sw_got}종목</b> 스냅샷이 표시 중입니다. GitHub Actions에서 <b>Run workflow</b>를 실행하면 {sw_total}종목 전체가 수집됩니다.</div>',
            unsafe_allow_html=True,
        )

    st.markdown(build_swing_home_brief_card_html(bundle), unsafe_allow_html=True)

    with st.expander("전체 브리핑 펼치기"):
        blocks = build_swing_full_brief_html(bundle, currency)
        st.markdown(blocks["top_grid_html"], unsafe_allow_html=True)
        st.markdown(blocks["sector_html"], unsafe_allow_html=True)
        st.markdown(blocks["badges_html"], unsafe_allow_html=True)
        presets_4 = resolve_strategy_presets(bundle.get("indicators_df"), bundle["swing_symbols"], bundle.get("rule_comp"))
        ro_cards = "".join(
            build_strategy_card_html(pi, is_active=(pi["mode"] == DEFAULT_STRATEGY_MODE)).replace("sr-ov-card sr-ov-card-strategy", "sr-preset-card")
            for pi in presets_4
        )
        st.markdown('<div class="sr-mini-sub">규칙 비교표 (보수형 / 기본형 / 균형형 / 적극형)</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="sr-lab-grid-4">{ro_cards}</div>', unsafe_allow_html=True)
        st.markdown(blocks["filings_html"], unsafe_allow_html=True)

    left_col, right_col = st.columns([6, 4], gap="medium")
    with left_col:
        with st.container(border=True):
            st.markdown('<div class="sr-bento-title" style="margin-bottom:4px;"><span>스윙 낙폭 TOP 5</span><span class="sr-bento-sub">민식이의 100 중 52주 고점 대비</span></div>', unsafe_allow_html=True)
            top5 = get_swing_top5_drawdown(bundle["indicators_df"], bundle["swing_symbols"])
            if top5.empty:
                st.info("표시할 스윙 낙폭 자료가 없습니다.")
            else:
                st.plotly_chart(build_core_top5_bar(top5, currency, bundle.get("usd_krw")), width="stretch")

    with right_col:
        st.markdown(build_swing_priority_bento_html(bundle, currency, limit=5), unsafe_allow_html=True)


def toggle_swing_verdict(current: str | None, clicked: str) -> str | None:
    """이미 활성화된 판정 카드를 다시 누르면 필터 해제(None)."""
    return None if current == clicked else clicked


def filter_swing_evals_by_verdict(evals: list[dict[str, Any]], active_verdict: str | None) -> list[dict[str, Any]]:
    """선택된 판정(active_verdict)으로 스윙 평가 목록을 필터링합니다."""
    if not active_verdict:
        return list(evals)
    return [
        r for r in evals
        if isinstance(r, dict) and DECISION_KO.get(str(r.get("decision", "")).upper(), "관망") == active_verdict
    ]


DEFAULT_STRATEGY_MODE = "균형형"
STRATEGY_DEFAULTS = [
    {"mode": "보수형", "code": "conservative", "dd": -20.0, "cap": 2, "accent": "#A67C52", "tint": "#F7F1E8"},
    {"mode": "기본형", "code": "baseline", "dd": -15.0, "cap": 3, "accent": "#2C6E49", "tint": "#EAF2ED"},
    {"mode": "균형형", "code": "balanced", "dd": -12.5, "cap": 4, "accent": "#1F6F78", "tint": "#E7F3F4"},
    {"mode": "적극형", "code": "active", "dd": -10.0, "cap": 4, "accent": "#1D3557", "tint": "#EBF0F6"},
]


def toggle_sector_filter(current: str | None, clicked: str) -> str | None:
    """이미 선택된 섹터 카드를 다시 누르면 전체 보기로 해제(None)."""
    return None if current == clicked else clicked


def resolve_strategy_presets(
    ind_df: pd.DataFrame | None,
    swing_syms: list[str],
    rule_comp: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """보수형/기본형/적극형 전략 기준과 100종목 실시간 평가 집계를 반환합니다."""
    rc_map: dict[str, dict[str, Any]] = {}
    if isinstance(rule_comp, dict):
        for p_item in (rule_comp.get("presets") or []):
            if isinstance(p_item, dict):
                rc_map[str(p_item.get("preset", "")).strip()] = p_item

    out: list[dict[str, Any]] = []
    for base in STRATEGY_DEFAULTS:
        rc = rc_map.get(base["code"], {})
        dd_val = base["dd"]
        if rc.get("max_drawdown_52w_pct") is not None:
            try:
                num = float(rc["max_drawdown_52w_pct"])
                dd_val = num if num < 0 else -num
            except (TypeError, ValueError):
                pass
        cap_val = base["cap"]
        if rc.get("max_orders_per_day") is not None:
            try:
                cap_val = int(rc["max_orders_per_day"])
            except (TypeError, ValueError):
                pass
        evals = evaluate_swing_for_strategy(ind_df, swing_syms, dd_val, cap_val)
        buy_syms = [r["symbol"] for r in evals if r["decision"] == "PLAN_BUY"]
        cap_cnt = sum(1 for r in evals if r["decision"] == "CAPPED")
        skip_cnt = sum(1 for r in evals if r["decision"] in {"SKIP", "NO_DATA"})
        blk_cnt = sum(1 for r in evals if r["decision"] == "BLOCKED")
        out.append({
            **base,
            "dd": dd_val,
            "cap": cap_val,
            "evals": evals,
            "buy_count": len(buy_syms),
            "cap_count": cap_cnt,
            "skip_count": skip_cnt + blk_cnt,
            "buy_syms": buy_syms,
        })
    return out


def evaluate_swing_for_strategy(
    ind_df: pd.DataFrame | None,
    swing_syms: list[str],
    dd_threshold: float,
    daily_cap: int,
) -> list[dict[str, Any]]:
    """선택된 전략 모드(낙폭 기준, 일일 상한)로 전체 스윙 종목을 실시간 재평가합니다."""
    if ind_df is None or ind_df.empty or "symbol" not in ind_df.columns:
        return []
    swing_set = set(swing_syms)
    sub = ind_df[ind_df["symbol"].astype(str).str.strip().str.upper().isin(swing_set)].copy()
    if sub.empty:
        return []
    sub["symbol"] = sub["symbol"].astype(str).str.strip().str.upper()
    rows: list[dict[str, Any]] = []
    for _, row in sub.iterrows():
        sym = row["symbol"]
        dd_raw = row.get("drawdown_52w_pct")
        close_raw = row.get("close")
        dd_num = pd.to_numeric(dd_raw, errors="coerce") if dd_raw is not None else float("nan")
        close_num = pd.to_numeric(close_raw, errors="coerce") if close_raw is not None else float("nan")
        rows.append({
            "symbol": sym,
            "drawdown_52w_pct": None if pd.isna(dd_num) else float(dd_num),
            "close": None if pd.isna(close_num) else float(close_num),
        })
    rows.sort(key=lambda r: (r["drawdown_52w_pct"] is None, r["drawdown_52w_pct"] if r["drawdown_52w_pct"] is not None else 999.0))
    buy_used = 0
    out: list[dict[str, Any]] = []
    for r in rows:
        dd = r["drawdown_52w_pct"]
        if dd is None:
            code = "NO_DATA"
            reason = "52주 낙폭 지표 데이터 부족"
        elif dd <= dd_threshold:
            if buy_used < daily_cap:
                code = "PLAN_BUY"
                reason = f"낙폭 기준 충족 (52주 {dd:.1f}% ≤ {_fmt_dd_thresh(dd_threshold)})"
                buy_used += 1
            else:
                code = "CAPPED"
                reason = f"기준 충족 · 일일 상한({daily_cap}건) 보류"
        else:
            code = "SKIP"
            reason = f"기준 미충족 (52주 {dd:.1f}% > {_fmt_dd_thresh(dd_threshold)})"
        out.append({
            "symbol": r["symbol"],
            "decision": code,
            "drawdown_52w_pct": dd,
            "close": r["close"],
            "reason": reason,
        })
    return out


def _fmt_dd_thresh(val: float) -> str:
    """낙폭 기준치를 소수점이 있을 때만 1자리로 유지합니다 (-20%, -15%, -12.5%, -10%)."""
    s = f"{float(val):.1f}"
    return (s[:-2] if s.endswith(".0") else s) + "%"


def build_strategy_card_html(preset_info: dict[str, Any], is_active: bool = False) -> str:
    """스윙 점검 상단 단일 클릭형 전략 규칙 카드(172px 고정 높이)."""
    accent = preset_info["accent"]
    tint = preset_info["tint"]
    mode = preset_info["mode"]
    dd_txt = _fmt_dd_thresh(preset_info["dd"])
    cap_txt = f"{preset_info['cap']}건"
    buy_syms = preset_info.get("buy_syms") or []
    full_names = html.escape(", ".join(ko_name(s) for s in buy_syms))
    chips = "".join(f'<span class="sr-chip">{ko_span(s)}</span>' for s in buy_syms[:2])
    if len(buy_syms) > 2:
        chips += f'<span class="sr-chip" title="{full_names}">+{len(buy_syms) - 2}</span>'
    if not chips:
        chips = '<span class="sr-muted" style="font-size:12px;">해당 종목 없음</span>'
    if is_active:
        style = f"border-top:4px solid {accent};border:2px solid {accent};border-top-width:4px;background:{tint};box-shadow:0 6px 16px rgba(31,36,33,0.08);"
        badge = f'<span class="sr-kpi-tag" style="color:{accent};background:#FFFDF9;">✓ 적용 중</span>'
    else:
        style = f"border-top:4px solid {accent};"
        badge = f'<span class="sr-pill" style="color:{DECISION_COLORS["매수 검토"]};background:{DECISION_BG["매수 검토"]};">매수 검토</span>'
    return (
        f'<div class="sr-ov-card sr-ov-card-strategy" style="{style}">'
        f'<div class="sr-kpi-card-top"><span class="sr-preset-name">{html.escape(mode)}</span>{badge}</div>'
        f'<div class="sr-preset-count" style="color:{accent};margin:2px 0;">{preset_info["buy_count"]}건</div>'
        f'<div class="sr-preset-meta" style="font-size:12.5px;">'
        f'<span>낙폭 기준 <b>{dd_txt}</b></span>'
        f'<span>일일 상한 <b>{cap_txt}</b></span>'
        f'<span>한도 보류 <b>{preset_info["cap_count"]}건</b></span>'
        f'<span>관망/제외 <b>{preset_info["skip_count"]}건</b></span>'
        f'</div>'
        f'<div class="sr-preset-chips">{chips}</div>'
        f'</div>'
    )


def build_sector_card_html(sec_name: str, count: int, avg_dd: float | None, is_active: bool = False) -> str:
    """공시·전체표 3x3 단일 클릭형 섹터 필터 카드(76px 고정 높이)."""
    dd_txt = f"{avg_dd:.1f}%" if avg_dd is not None else "-"
    dd_color = "#9E3824" if (avg_dd is not None and avg_dd <= -15.0) else INK_CHARCOAL
    if is_active:
        style = f"border:2px solid #2C6E49;border-top:4px solid #2C6E49;background:#EAF2ED;box-shadow:0 6px 14px rgba(44,110,73,0.10);"
        tag = '<span class="sr-kpi-tag" style="color:#2C6E49;background:#FFFDF9;margin-left:6px;">✓ 선택됨</span>'
    else:
        style = "border-top:3px solid #D8CFC0;"
        tag = ""
    return (
        f'<div class="sr-ov-card sr-ov-card-sector" style="{style}">'
        f'<div><div class="sr-sector-name" style="display:flex;align-items:center;">{html.escape(sec_name)}{tag}</div>'
        f'<div class="sr-sector-meta">수집 {count}종목</div></div>'
        f'<div class="sr-sector-dd" style="color:{dd_color};">{dd_txt}</div>'
        f'</div>'
    )


def _cb_set_strategy(mode: str) -> None:
    st.session_state["swing_strategy_mode"] = mode


def _cb_toggle_verdict(verdict: str) -> None:
    cur = st.session_state.get("swing_verdict_filter")
    st.session_state["swing_verdict_filter"] = toggle_swing_verdict(cur, verdict)


def _cb_toggle_sector(sec_name: str) -> None:
    cur = st.session_state.get("table_sector_filter")
    st.session_state["table_sector_filter"] = toggle_sector_filter(cur, sec_name)


def render_overlay_card_button(
    card_html: str,
    btn_key: str,
    kind: str,
    on_click: Any = None,
    args: tuple[Any, ...] = (),
) -> bool:
    """Styled HTML Bento 카드 위에 투명 native st.button(on_click)을 직접 덮어 즉시 반응하는 단일 클릭 카드로 만듭니다."""
    with st.container():
        st.markdown(f'<div class="sr-ov-wrap">{card_html}</div>', unsafe_allow_html=True)
        clicked = st.button(" ", key=btn_key, on_click=on_click, args=args, use_container_width=True)
    return clicked


def build_kpi_card_html(label: str, count: int, is_active: bool = False) -> str:
    """스윙 점검 탭용 Warm Ivory Bento KPI 카드 HTML (선택 시 테두리·배경·선택됨 태그 강조)."""
    accent_map = {
        "매수 검토": "#2C6E49",
        "한도 보류": "#A67C52",
        "관망": "#5B615D",
        "제외": "#9E3E2E",
    }
    fg = accent_map.get(label, DECISION_COLORS.get(label, "#4A4E4B"))
    bg_tint = DECISION_BG.get(label, "#EFECE6")
    if is_active:
        card_style = f"border:2px solid {fg};border-top:4px solid {fg};background:{bg_tint};box-shadow:0 6px 16px rgba(31,36,33,0.08);"
        tag_html = f'<span class="sr-kpi-tag" style="color:{fg};background:#FFFDF9;">✓ 선택됨</span>'
    else:
        card_style = f"border-top:4px solid {fg};"
        tag_html = ""
    return (
        f'<div class="sr-ov-card sr-ov-card-kpi" style="{card_style}">'
        f'<div class="sr-kpi-card-top"><span class="sr-stat-label">{html.escape(label)}</span>{tag_html}</div>'
        f'<div class="sr-stat-val" style="color:{fg};">{count}건</div>'
        f'</div>'
    )


def build_unified_swing_table_html(
    rows: list[dict[str, Any]],
    active_mode: str,
    currency: str,
    usd_krw: float | None,
) -> str:
    """스윙 점검 단일 통합 마스터 표: 종목 · 현재가 · 52주 낙폭 · 사유 · 보수형 · 기본형 · 균형형 · 적극형."""
    if not rows:
        return '<div class="sr-bento"><div class="sr-muted">조건에 맞는 스윙 종목이 없습니다.</div></div>'
    tint_map = {d["mode"]: d["tint"] for d in STRATEGY_DEFAULTS}
    accent_map = {d["mode"]: d["accent"] for d in STRATEGY_DEFAULTS}
    price_hdr = "현재가 (원)" if (currency == "KRW" and usd_krw) else "현재가 ($)"

    def _th_style(mode: str) -> str:
        if mode == active_mode:
            return f' style="background:{tint_map[mode]};color:{accent_map[mode]};font-weight:800;"'
        return ""

    def _td_style(mode: str) -> str:
        if mode == active_mode:
            return f' style="background:{tint_map[mode]};"'
        return ""

    body = []
    for r in rows:
        sym = str(r["symbol"]).upper()
        p_txt = html.escape(format_price(r.get("close"), currency, usd_krw))
        dd = r.get("drawdown_52w_pct")
        dd_txt = f"{float(dd):.2f}%" if dd is not None and pd.notna(dd) else "-"
        dd_cls = ' class="num sr-dd-deep"' if (dd is not None and pd.notna(dd) and float(dd) <= -25.0) else ' class="num"'
        reason = html.escape(str(r.get("reason") or "-"))
        decs = r.get("decisions") or {}
        cols_html = "".join(
            f'<td class="ctr"{_td_style(m)}>{pill_html(decs.get(m, "관망"))}</td>'
            for m in ("보수형", "기본형", "균형형", "적극형")
        )
        body.append(
            f'<tr>'
            f'<td>{ko_span(sym, bold=True)}</td>'
            f'<td class="num">{p_txt}</td>'
            f'<td{dd_cls}>{dd_txt}</td>'
            f'<td style="font-size:12.5px;color:{TEXT_MUTED};">{reason}</td>'
            f'{cols_html}'
            f'</tr>'
        )
    hdr_modes = "".join(f'<th class="ctr"{_th_style(m)}>{m}</th>' for m in ("보수형", "기본형", "균형형", "적극형"))
    return (
        f'<div class="sr-table-card"><table class="sr-table">'
        f'<thead><tr><th>종목</th><th class="num">{price_hdr}</th><th class="num">52주 낙폭</th><th>사유 ({html.escape(active_mode)} 기준)</th>{hdr_modes}</tr></thead>'
        f'<tbody>{"".join(body)}</tbody>'
        f'</table></div>'
    )


def build_unified_swing_rows(
    presets: list[dict[str, Any]],
    active_mode: str,
) -> list[dict[str, Any]]:
    """4개 전략 프리셋 평가 결과를 종목별 단일 행 리스트로 통합합니다."""
    by_sym: dict[str, dict[str, Any]] = {}
    for p_info in presets:
        m = p_info["mode"]
        for ev in (p_info.get("evals") or []):
            sym = str(ev.get("symbol", "")).strip().upper()
            if not sym:
                continue
            entry = by_sym.setdefault(sym, {
                "symbol": sym,
                "close": ev.get("close"),
                "drawdown_52w_pct": ev.get("drawdown_52w_pct"),
                "reason": "",
                "decisions": {},
                "active_code": "SKIP",
            })
            code = str(ev.get("decision", "SKIP")).upper()
            entry["decisions"][m] = DECISION_KO.get(code, "관망")
            if m == active_mode:
                entry["reason"] = ev.get("reason") or "-"
                entry["active_code"] = code
                entry["close"] = ev.get("close") if ev.get("close") is not None else entry["close"]
                entry["drawdown_52w_pct"] = ev.get("drawdown_52w_pct") if ev.get("drawdown_52w_pct") is not None else entry["drawdown_52w_pct"]

    rows = list(by_sym.values())
    for r in rows:
        vals = set(r["decisions"].values())
        r["is_divergent"] = len(vals) > 1
    rows.sort(key=lambda r: (r["drawdown_52w_pct"] is None, r["drawdown_52w_pct"] if r["drawdown_52w_pct"] is not None else 999.0))
    return rows


def render_swing_tab(bundle: dict[str, Any], currency: str) -> None:
    usd_krw = bundle.get("usd_krw")
    swing_syms = bundle["swing_symbols"]
    ind_df = bundle["indicators_df"]
    rule_comp = bundle["rule_comp"]

    presets = resolve_strategy_presets(ind_df, swing_syms, rule_comp)
    if "swing_strategy_mode" not in st.session_state or st.session_state["swing_strategy_mode"] not in {"보수형", "기본형", "균형형", "적극형"}:
        st.session_state["swing_strategy_mode"] = DEFAULT_STRATEGY_MODE
    active_mode = st.session_state["swing_strategy_mode"]
    active_preset = next((p for p in presets if p["mode"] == active_mode), presets[2] if len(presets) > 2 else presets[0])

    # 1) 4 Clickable Strategy Rule Cards (보수형 · 기본형 · 균형형 · 적극형)
    st.markdown('<div class="sr-section-title">전략 모드 선택 (클릭 시 전체 100종목 즉시 재평가)</div>', unsafe_allow_html=True)
    sc_cols = st.columns(4, gap="small")
    for idx, p_info in enumerate(presets):
        with sc_cols[idx]:
            render_overlay_card_button(
                build_strategy_card_html(p_info, is_active=(p_info["mode"] == active_mode)),
                btn_key=f"v461_strat_{idx}",
                kind="strategy",
                on_click=_cb_set_strategy,
                args=(p_info["mode"],),
            )

    all_rows = build_unified_swing_rows(presets, active_mode)
    if not all_rows:
        st.info("스윙 점검 자료가 아직 없습니다.")
        return

    # 섹터/검색 현재 상태 반영해 KPI 카드 집계 동기화
    cur_sec_opt = str(st.session_state.get("v41_sw_sec", f"전체 ({len(swing_syms)})"))
    cur_q = str(st.session_state.get("v41_sw_q", "")).strip().lower()

    def _keep_vals(sym: str, sec_val: str, q_val: str) -> bool:
        s = str(sym or "").strip().upper()
        if not sec_val.startswith("전체") and sector_of(s) != sec_val:
            return False
        if q_val and (q_val not in ko_name(s).lower() and q_val not in s.lower()):
            return False
        return True

    kpi_rows = [r for r in all_rows if _keep_vals(r["symbol"], cur_sec_opt, cur_q)]
    counts_ko = {"매수 검토": 0, "한도 보류": 0, "관망": 0, "제외": 0}
    for r in kpi_rows:
        lbl = r["decisions"].get(active_mode, "관망")
        if lbl in counts_ko:
            counts_ko[lbl] += 1

    # 2) 4 Clickable Verdict KPI Cards (매수 검토 · 한도 보류 · 관망 · 제외)
    if "swing_verdict_filter" not in st.session_state:
        st.session_state["swing_verdict_filter"] = None
    active_verdict = st.session_state["swing_verdict_filter"]
    if active_verdict not in ("매수 검토", "한도 보류", "관망", "제외"):
        active_verdict = None
        st.session_state["swing_verdict_filter"] = None

    kpi_cols = st.columns(4, gap="small")
    for idx, k in enumerate(("매수 검토", "한도 보류", "관망", "제외")):
        with kpi_cols[idx]:
            render_overlay_card_button(
                build_kpi_card_html(k, counts_ko[k], is_active=(active_verdict == k)),
                btn_key=f"v461_kpi_{idx}",
                kind="kpi",
                on_click=_cb_toggle_verdict,
                args=(k,),
            )

    # 3) Compact Filter Strip inside Warm Ivory Bento card bar
    with st.container():
        st.markdown('<span class="sr-filter-bar-marker"></span>', unsafe_allow_html=True)
        fc1, fc2, fc3, fc4 = st.columns([2.2, 2.0, 2.0, 1.3], vertical_alignment="bottom")
        with fc1:
            sec_opt = st.selectbox("섹터 필터", [f"전체 ({len(swing_syms)})"] + SECTOR_ORDER, index=0, key="v41_sw_sec")
        with fc2:
            q = st.text_input("종목 검색 (한글명 또는 티커)", value="", placeholder="예: 애플, 마이크로, MSFT", key="v41_sw_q").strip().lower()
        with fc3:
            only_div = st.checkbox("판정이 갈리는 종목만 보기", value=False, key="v461_sw_div")
        with fc4:
            show_all = st.checkbox("전체 행 표시", value=False, key="v41_sw_all")

    table_rows = [r for r in all_rows if _keep_vals(r["symbol"], sec_opt, q)]
    if active_verdict:
        table_rows = [r for r in table_rows if r["decisions"].get(active_mode) == active_verdict]
    if only_div:
        table_rows = [r for r in table_rows if r.get("is_divergent")]

    # 4) ONE Single Unified Table — 전략별 판정 비교표
    st.markdown('<div class="sr-section-title">전략별 판정 비교표</div>', unsafe_allow_html=True)
    chip_parts = [
        f'<span class="sr-pill" style="color:{active_preset["accent"]};background:{active_preset["tint"]};">'
        f'전략: {active_mode} ({_fmt_dd_thresh(active_preset["dd"])} / 상한 {active_preset["cap"]}건)</span>'
    ]
    if active_verdict:
        fg = DECISION_COLORS.get(active_verdict, "#2C6E49")
        bg = DECISION_BG.get(active_verdict, "#E6F0EA")
        chip_parts.append(
            f'<span class="sr-pill" style="color:{fg};background:{bg};">필터 적용 중: {active_verdict} ({len(table_rows)}건)</span>'
        )
    if not sec_opt.startswith("전체"):
        chip_parts.append(f'<span class="sr-pill" style="color:#2C6E49;background:#EAF2ED;">섹터: {html.escape(sec_opt)}</span>')
    if only_div:
        chip_parts.append(f'<span class="sr-pill" style="color:#8C5E26;background:#F5ECDC;">판정 갈림 종목 ({len(table_rows)}건)</span>')
    st.markdown(
        f'<div style="display:flex;align-items:center;flex-wrap:wrap;gap:8px;margin:2px 0 10px 0;">{"".join(chip_parts)}</div>',
        unsafe_allow_html=True,
    )

    total_rows = len(table_rows)
    shown_rows = table_rows if (show_all or not sec_opt.startswith("전체") or q or active_verdict or only_div) else table_rows[:25]
    st.markdown(build_unified_swing_table_html(shown_rows, active_mode, currency, usd_krw), unsafe_allow_html=True)
    if total_rows > len(shown_rows):
        st.caption(f"상위 {len(shown_rows)} / {total_rows}건 표시 중 — '전체 행 표시'를 켜거나 섹터·판정 필터를 선택하세요.")

# ==============================================================================
# v4.7 종목 연구소 — 민식이 맞춤 의견종합 체계 (Q1~Q18, D12/D13 반영)
# ==============================================================================

def _num(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        n = float(val)
        return None if (n != n or n in (float("inf"), float("-inf"))) else n
    except (TypeError, ValueError):
        return None


def _fmt_pct(val: float | None, decimals: int = 1, signed: bool = False) -> str:
    n = _num(val)
    if n is None:
        return "집계 없음"
    return f"{n:+.{decimals}f}%" if signed else f"{n:.{decimals}f}%"


def _fmt_krw_usd_compact(usd_val: float | None, currency: str, usd_krw: float | None) -> str:
    n = _num(usd_val)
    if n is None:
        return "집계 없음"
    usd_val = n
    fx = _num(usd_krw)
    if currency == "KRW" and fx is not None and fx > 0:
        krw = usd_val * fx
        if abs(krw) >= 1e12:
            return f"{krw / 1e12:.2f}조원"
        if abs(krw) >= 1e8:
            return f"{krw / 1e8:.1f}억원"
        return f"{krw:,.0f}원"
    if abs(usd_val) >= 1e9:
        return f"${usd_val / 1e9:.2f}B"
    if abs(usd_val) >= 1e6:
        return f"${usd_val / 1e6:.1f}M"
    return f"${usd_val:,.2f}"


def _has_dividend(res: dict[str, Any], today_date: Any = None) -> bool:
    """D13: 배당수익률 > 0 이거나 다가오는 배당락일이 있을 때만 True."""
    div_y = _num(res.get("dividendYield"))
    if div_y is not None and div_y > 0:
        return True
    ex_iso = res.get("exDividendDate")
    if ex_iso:
        try:
            target = datetime.fromisoformat(str(ex_iso)[:10]).date()
            ref = today_date or datetime.now(tz=KST).date()
            if (target - ref).days >= 0:
                return True
        except Exception:
            pass
    return False


def _d_day_label(iso_date: str | None, prefix: str = "실적", today_date: Any = None) -> tuple[str, str]:
    """ISO 날짜를 한국어 D-Day 배지 텍스트와 종류('future'|'past'|'none')로 변환."""
    if not iso_date:
        return (f"{prefix} 미정" if prefix == "실적" else ""), "none"
    try:
        target = datetime.fromisoformat(str(iso_date)[:10]).date()
        ref = today_date or datetime.now(tz=KST).date()
        diff = (target - ref).days
        if diff > 0:
            return f"{prefix} D-{diff}", "future"
        if diff == 0:
            return f"{prefix} 오늘", "future"
        if prefix == "배당락일":
            return f"최근 배당락일 ({target.isoformat()})", "past"
        return f"최근 {prefix} ({target.isoformat()})", "past"
    except Exception:
        return (f"{prefix} 미정" if prefix == "실적" else ""), "none"


def _valuation_pill(label: str, fg: str = "#5F5B53", bg: str = "#EFECE6") -> str:
    return f'<span class="sr-pill" style="color:{fg};background:{bg};white-space:nowrap;">{html.escape(label)}</span>'


def _judge_multiple(val: float | None, low: float, high: float) -> tuple[str, str, str]:
    if val is None or val <= 0:
        return "집계 없음", "#7A746A", "#ECE7DE"
    if val < low:
        return "저렴", "#23533A", "#E6F0EA"
    if val <= high:
        return "비슷", "#5F5B53", "#EFECE6"
    return "비쌈", "#8C3B32", "#F4E4E2"


def _get_symbol_research(bundle: dict[str, Any], symbol: str) -> dict[str, Any]:
    snap = bundle.get("research_snapshot") or {}
    syms = snap.get("symbols") if isinstance(snap, dict) else {}
    if isinstance(syms, dict):
        data = syms.get(symbol.upper())
        if isinstance(data, dict):
            return data
    return {}


def _compute_trend_metrics(ohlcv_df: pd.DataFrame, symbol: str) -> dict[str, Any]:
    out: dict[str, Any] = {
        "ma_gaps": {},
        "alignment": "집계 없음",
        "knife_state": "이력 부족",
        "rsi14": None,
        "ret_5d": None,
        "ret_20d": None,
        "ret_60d": None,
        "mdd_1y": None,
        "high_52w": None,
        "low_52w": None,
        "recovery_days_est": None,
    }
    if ohlcv_df is None or ohlcv_df.empty or "symbol" not in ohlcv_df.columns or "close" not in ohlcv_df.columns:
        return out
    sub = ohlcv_df[ohlcv_df["symbol"].astype(str).str.strip().str.upper() == symbol.upper()].copy()
    if sub.empty:
        return out
    if "date" in sub.columns:
        sub = sub.sort_values("date")
    closes = pd.to_numeric(sub["close"], errors="coerce").dropna().reset_index(drop=True)
    if len(closes) < 5:
        return out
    last = float(closes.iloc[-1])
    for w in (20, 60, 120, 200):
        if len(closes) >= w:
            ma = float(closes.iloc[-w:].mean())
            if ma > 0:
                out["ma_gaps"][w] = (last / ma - 1.0) * 100.0
    if all(w in out["ma_gaps"] for w in (20, 60, 120)):
        ma20 = float(closes.iloc[-20:].mean())
        ma60 = float(closes.iloc[-60:].mean())
        ma120 = float(closes.iloc[-120:].mean())
        if ma20 > ma60 > ma120:
            out["alignment"] = "정배열 (단기>중기>장기)"
        elif ma20 < ma60 < ma120:
            out["alignment"] = "역배열 (단기<중기<장기)"
        else:
            out["alignment"] = "혼조 구간"
    if 20 in out["ma_gaps"] and 60 in out["ma_gaps"]:
        g20, g60 = out["ma_gaps"][20], out["ma_gaps"][60]
        if g20 < -3.0 and g60 < -5.0:
            out["knife_state"] = "떨어지는 칼날 주의 (단기·중기 하회)"
        elif g20 >= 0.0:
            out["knife_state"] = "바닥 다지기 / 단기선 안착"
        else:
            out["knife_state"] = "관망 구간 (단기 반등 대기)"
    if len(closes) >= 15:
        delta = closes.diff().dropna()
        gain = delta.clip(lower=0).tail(14).mean()
        loss = (-delta.clip(upper=0)).tail(14).mean()
        out["rsi14"] = (100.0 if gain > 0 else 50.0) if loss == 0 else (100.0 - (100.0 / (1.0 + float(gain) / float(loss))))
    for d, key in ((5, "ret_5d"), (20, "ret_20d"), (60, "ret_60d")):
        if len(closes) > d:
            prev = float(closes.iloc[-(d + 1)])
            if prev > 0:
                out[key] = (last / prev - 1.0) * 100.0
    win = closes.tail(252)
    out["high_52w"] = float(win.max())
    out["low_52w"] = float(win.min())
    roll_max = win.cummax()
    dd = (win / roll_max - 1.0) * 100.0
    out["mdd_1y"] = float(dd.min())

    # Q13: 과거 -10% 이상 조정 후 전고점 95% 회복까지 평균 거래일 계산
    rec_days: list[int] = []
    if len(win) >= 40:
        arr = win.to_numpy()
        i = 0
        while i < len(arr) - 10:
            peak = float(arr[:i + 1].max())
            if peak > 0 and (arr[i] / peak - 1.0) * 100.0 <= -10.0:
                target = peak * 0.95
                found = None
                for j in range(i + 1, len(arr)):
                    if arr[j] >= target:
                        found = j - i
                        break
                if found is not None:
                    rec_days.append(found)
                    i = i + found + 5
                    continue
            i += 1
    if rec_days:
        out["recovery_days_est"] = int(round(sum(rec_days) / len(rec_days)))
    return out


def _compute_top_peer_correlations(
    ohlcv_df: pd.DataFrame,
    symbol: str,
    candidates: list[str],
    top_n: int = 3,
) -> list[tuple[str, float]]:
    """활성 전략 후보군 중 최근 60거래일 수익률 상관계수 상위 N개 반환."""
    peers = [c for c in candidates if c != symbol]
    if not peers or ohlcv_df is None or ohlcv_df.empty or not {"symbol", "date", "close"}.issubset(ohlcv_df.columns):
        return []
    sub = ohlcv_df[ohlcv_df["symbol"].astype(str).str.strip().str.upper().isin(set([symbol] + peers))].copy()
    if sub.empty:
        return []
    sub["symbol"] = sub["symbol"].astype(str).str.strip().str.upper()
    piv = sub.pivot_table(index="date", columns="symbol", values="close", aggfunc="last").sort_index().tail(65)
    if symbol not in piv.columns:
        return []
    rets = piv.pct_change().dropna(how="all")
    if len(rets) < 15 or symbol not in rets.columns:
        return []
    scored: list[tuple[str, float]] = []
    s_ret = rets[symbol]
    for p_sym in peers:
        if p_sym not in rets.columns:
            continue
        pair = pd.concat([s_ret, rets[p_sym]], axis=1).dropna()
        if len(pair) < 15:
            continue
        c_val = float(pair.iloc[:, 0].corr(pair.iloc[:, 1]))
        if pd.notna(c_val):
            scored.append((p_sym, c_val))
    scored.sort(key=lambda x: abs(x[1]), reverse=True)
    return scored[:max(1, top_n)]


def _compute_peer_correlation(ohlcv_df: pd.DataFrame, symbol: str, candidates: list[str]) -> tuple[str | None, float | None]:
    """활성 전략 후보군 중 최근 60거래일 수익률 상관계수가 가장 높은 종목 반환."""
    top = _compute_top_peer_correlations(ohlcv_df, symbol, candidates, top_n=1)
    return top[0] if top else (None, None)


def build_research_summary_header_html(
    sym: str,
    ind_row: dict[str, Any],
    res: dict[str, Any],
    trend: dict[str, Any],
    currency: str,
    usd_krw: float | None,
    today_date: Any = None,
) -> str:
    price = _num(ind_row.get("close"))
    dd = _num(ind_row.get("drawdown_52w_pct"))
    price_txt = format_price(price, currency, usd_krw)
    dd_txt = f"{dd:.1f}%" if dd is not None else "-"
    sec_txt = html.escape(sector_of(sym))

    earn_txt, earn_kind = _d_day_label(res.get("nextEarningsDate"), prefix="실적", today_date=today_date)
    earn_fg, earn_bg = ("#8C5E26", "#F5ECDC") if earn_kind == "future" else ("#5F5B53", "#EFECE6")

    badges = [_valuation_pill(earn_txt, earn_fg, earn_bg)]
    # D13: 배당/배당락일 배지는 실제 배당이 있을 때만 표시 (무배당 종목은 완전 숨김!)
    if _has_dividend(res, today_date=today_date):
        div_y = _num(res.get("dividendYield"))
        ex_lbl, ex_kind = _d_day_label(res.get("exDividendDate"), prefix="배당락일", today_date=today_date)
        parts = []
        if div_y is not None and div_y > 0:
            parts.append(f"배당 {div_y * 100:.2f}%")
        if ex_kind != "none" and ex_lbl:
            parts.append(ex_lbl)
        if parts:
            d_fg, d_bg = ("#23533A", "#E6F0EA") if ex_kind == "future" else ("#5F5B53", "#EFECE6")
            badges.append(_valuation_pill(" · ".join(parts), d_fg, d_bg))

    # 52W band
    low_52, high_52 = trend.get("low_52w"), trend.get("high_52w")
    if price is not None and low_52 is not None and high_52 is not None and high_52 > low_52:
        pos = max(0.0, min(100.0, (price - low_52) / (high_52 - low_52) * 100.0))
        low_txt = html.escape(format_price(low_52, currency, usd_krw))
        high_txt = html.escape(format_price(high_52, currency, usd_krw))
        band_html = (
            f'<div style="margin-top:10px;">'
            f'<div style="display:flex;justify-content:space-between;font-size:12px;color:{TEXT_MUTED};">'
            f'<span>52주 저점 {low_txt}</span><span>현재 위치 {pos:.0f}%</span><span>52주 고점 {high_txt}</span></div>'
            f'<div class="sr-range-track"><div class="sr-range-fill" style="left:0;width:{pos:.1f}%;"></div>'
            f'<div class="sr-range-dot" style="left:{pos:.1f}%;"></div></div></div>'
        )
    else:
        band_html = f'<div class="sr-muted" style="font-size:12.5px;margin-top:8px;">52주 가격 범위: 집계 없음</div>'

    return (
        f'<div class="sr-bento" style="margin-bottom:14px;">'
        f'<div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:12px;">'
        f'<div><div style="font-size:22px;font-weight:800;color:{INK_CHARCOAL};">{ko_span(sym, bold=True)} '
        f'<span style="font-size:13px;font-weight:600;color:{TEXT_MUTED};">· {sec_txt}</span></div>'
        f'<div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;">{"".join(badges)}</div></div>'
        f'<div style="text-align:right;">'
        f'<div style="font-size:24px;font-weight:800;color:{INK_CHARCOAL};">{html.escape(price_txt)}</div>'
        f'<div style="font-size:13.5px;font-weight:700;color:#9E3E24;">52주 고점 대비 {dd_txt}</div>'
        f'</div></div>'
        f'{band_html}</div>'
    )


def build_strengths_cautions_html(
    sym: str,
    ind_row: dict[str, Any],
    res: dict[str, Any],
    trend: dict[str, Any],
    sec_avg_dd: float | None,
    corr_sym: str | None = None,
    corr_val: float | None = None,
    today_date: Any = None,
) -> str:
    """Q1~Q18 객관 지표 기반 핵심 강점(2~3줄) · 주의점(2~3줄) 요약 (AI 매수/매도 점수 없음)."""
    strengths: list[str] = []
    cautions: list[str] = []

    rev_g = _num(res.get("revenueGrowth"))
    op_m = _num(res.get("operatingMargins"))
    fcf = _num(res.get("freeCashflow"))
    cr = _num(res.get("currentRatio"))
    dte = _num(res.get("debtToEquity"))
    surprises = res.get("earningsSurprises") or []
    price = _num(ind_row.get("close"))
    dd = _num(ind_row.get("drawdown_52w_pct"))
    vol20 = _num(ind_row.get("vol_20d_ann_pct"))
    t_mean = _num(res.get("targetMean"))
    short_pct = _num(res.get("shortPercentOfFloat"))

    # 강점 도출
    if rev_g is not None and rev_g >= 0.08:
        strengths.append(f"매출이 전년 대비 <b>{rev_g * 100:+.1f}%</b> 성장하며 외형 체력이 견고합니다.")
    if fcf is not None and fcf > 0 and cr is not None and cr >= 1.2:
        strengths.append(f"잉여현금흐름이 흑자이고 유동비율(<b>{cr:.2f}배</b>)도 여유 있어 단기 재무가 안정적입니다.")
    elif op_m is not None and op_m >= 0.15:
        strengths.append(f"영업이익률 <b>{op_m * 100:.1f}%</b>로 수익 창출력이 양호합니다.")
    beats = sum(1 for x in surprises[:4] if isinstance(x, dict) and (_num(x.get("surprisePct")) or 0.0) > 0)
    if beats >= 3:
        strengths.append(f"최근 4분기 중 <b>{beats}분기</b> 연속 시장 예상을 웃도는 실적을 기록했습니다.")
    if t_mean is not None and price and price > 0 and (t_mean / price - 1.0) >= 0.12:
        strengths.append(f"애널리스트 평균 목표가 대비 <b>{(t_mean / price - 1.0) * 100:+.1f}%</b> 여력이 열려 있습니다.")
    if dd is not None and sec_avg_dd is not None and abs(dd - sec_avg_dd) <= 4.5:
        strengths.append(f"개별 악재보다 {html.escape(sector_of(sym))} 섹터 동반 조정({sec_avg_dd:.1f}%) 성격이 큽니다.")
    if not strengths:
        strengths.append("핵심 재무·실적 데이터가 충분히 쌓이면 강점 요인이 자동으로 표시됩니다.")

    # 주의점 도출
    if vol20 is not None and vol20 >= 38.0:
        cautions.append(f"20일 연환산 변동성이 <b>{vol20:.1f}%</b>로 높아 단기 가격 흔들림이 큽니다.")
    if trend.get("mdd_1y") is not None and float(trend["mdd_1y"]) <= -30.0:
        cautions.append(f"최근 1년 최대낙폭(MDD)이 <b>{trend['mdd_1y']:.1f}%</b>에 달해 손실 방어 확인이 필요합니다.")
    if "떨어지는 칼날" in str(trend.get("knife_state", "")):
        cautions.append("단기·중기 이동평균선을 모두 밑돌아 바닥 확인 전 성급한 진입에 주의하세요.")
    if dte is not None and dte >= 120.0:
        cautions.append(f"부채비율(<b>{dte:.0f}%</b>)이 높아 금리 변동 시 이자 부담을 함께 점검해야 합니다.")
    if short_pct is not None and short_pct >= 0.05:
        cautions.append(f"공매도 비중이 <b>{short_pct * 100:.1f}%</b>로 수급 변동성 가능성이 있습니다.")
    earn_lbl, earn_kind = _d_day_label(res.get("nextEarningsDate"), prefix="실적", today_date=today_date)
    if earn_kind == "future":
        try:
            diff = (datetime.fromisoformat(str(res["nextEarningsDate"])[:10]).date() - (today_date or datetime.now(tz=KST).date())).days
            if 0 <= diff <= 21:
                cautions.append(f"<b>{earn_lbl}</b> 발표가 임박해 실적 전후 급등락에 유의해야 합니다.")
        except Exception:
            pass
    if corr_sym and corr_val is not None and corr_val >= 0.72:
        cautions.append(f"활성 후보 {ko_span(corr_sym)}와 상관계수 <b>{corr_val:.2f}</b>로 함께 움직일 가능성이 높습니다.")
    if not cautions:
        cautions.append("현재 지표상 두드러진 단기 경고 신호는 없으나, 실적 일정과 수급을 계속 확인하세요.")

    def _ul(items: list[str], dot_color: str) -> str:
        return "".join(
            f'<div style="display:flex;gap:8px;align-items:flex-start;padding:5px 0;font-size:13.5px;line-height:1.45;color:{INK_CHARCOAL};">'
            f'<span style="color:{dot_color};font-weight:900;flex-shrink:0;">•</span><span>{it}</span></div>'
            for it in items[:3]
        )

    left_card = (
        f'<div class="sr-bento" style="border-top:4px solid #2C6E49;">'
        f'<div class="sr-bento-title"><span style="color:#23533A;">핵심 강점</span>'
        f'<span class="sr-bento-sub">객관 지표 기반</span></div>'
        f'{_ul(strengths, "#2C6E49")}</div>'
    )
    right_card = (
        f'<div class="sr-bento" style="border-top:4px solid #9E3E2E;">'
        f'<div class="sr-bento-title"><span style="color:#8C3B32;">주의점</span>'
        f'<span class="sr-bento-sub">리스크 · 타이밍 점검</span></div>'
        f'{_ul(cautions, "#9E3E2E")}</div>'
    )
    return f'<div class="sr-lab-grid-2">{left_card}{right_card}</div>'


def build_research_valuation_card_html(res: dict[str, Any], today_date: Any = None) -> tuple[str, list[tuple[str, str]]]:
    """Q10 밸류에이션 (쉬운 풀이) — raw 수치는 hover title과 접이식 원본 보기에만 배치."""
    raw_items: list[tuple[str, str]] = []
    rows_html: list[str] = []

    def _add_row(name: str, desc: str, raw_val: str, badge: str, fg: str, bg: str) -> None:
        raw_items.append((name, raw_val))
        title_attr = html.escape(f"{name}: {raw_val}")
        rows_html.append(
            f'<div class="sr-val-row" title="{title_attr}">'
            f'<div><div class="sr-val-name">{html.escape(name)}</div>'
            f'<div class="sr-val-desc">{html.escape(desc)}</div></div>'
            f'{_valuation_pill(badge, fg, bg)}</div>'
        )

    pe = _num(res.get("forwardPE")) or _num(res.get("trailingPE"))
    lbl, fg, bg = _judge_multiple(pe, 18.0, 30.0)
    _add_row("PER (이익 대비 주가)", "지금 버는 돈에 비해 주가가 비싼지 싼지 보여줍니다.", f"{pe:.1f}배" if pe is not None else "집계 없음", lbl, fg, bg)

    pbr = _num(res.get("priceToBook"))
    lbl, fg, bg = _judge_multiple(pbr, 2.5, 6.0)
    _add_row("PBR (자산 대비 주가)", "회사의 장부상 순자산과 비교한 주가 수준입니다.", f"{pbr:.2f}배" if pbr is not None else "집계 없음", lbl, fg, bg)

    psr = _num(res.get("priceToSalesTrailing12Months"))
    lbl, fg, bg = _judge_multiple(psr, 3.0, 8.0)
    _add_row("PSR (매출 대비 주가)", "이익이 들쭉날쭉해도 매출 규모로 가늠합니다.", f"{psr:.2f}배" if psr is not None else "집계 없음", lbl, fg, bg)

    peg = _num(res.get("pegRatio"))
    lbl, fg, bg = _judge_multiple(peg, 1.0, 2.0)
    _add_row("PEG (성장성 반영 가격)", "앞으로의 이익 성장 속도를 감안한 가격 부담입니다.", f"{peg:.2f}" if peg is not None else "집계 없음", lbl, fg, bg)

    ev = _num(res.get("enterpriseToEbitda"))
    lbl, fg, bg = _judge_multiple(ev, 12.0, 20.0)
    _add_row("EV/EBITDA (현금 창출 대비)", "부채까지 포함해 영업으로 버는 현금과 비교합니다.", f"{ev:.1f}배" if ev is not None else "집계 없음", lbl, fg, bg)

    # D13: 배당이 있는 경우에만 배당 raw 수치를 원본 수치 목록에 추가
    if _has_dividend(res, today_date=today_date):
        div_y = _num(res.get("dividendYield"))
        ex_iso = res.get("exDividendDate")
        raw_items.append(("배당수익률 / 배당락일", f"{div_y * 100:.2f}% ({ex_iso or '날짜 미정'})" if div_y else (ex_iso or "-")))

    return "".join(rows_html), raw_items


def build_pillar_cards_html(
    sym: str,
    ind_row: dict[str, Any],
    res: dict[str, Any],
    trend: dict[str, Any],
    sec_avg_dd: float | None,
    currency: str,
    usd_krw: float | None,
    corr_sym: str | None = None,
    corr_val: float | None = None,
    today_date: Any = None,
    mkt_dd: float | None = None,
    mkt_label: str = "시장 평균",
    corr_peers: list[tuple[str, float]] | None = None,
) -> tuple[str, str, list[tuple[str, str]]]:
    """2x2 시각형 Bento 필러 카드 HTML과 원본 수치 목록을 반환합니다."""
    price = _num(ind_row.get("close"))
    dd = _num(ind_row.get("drawdown_52w_pct"))
    vr = _num(ind_row.get("vol_ratio_20d"))
    vol20 = _num(ind_row.get("vol_20d_ann_pct"))
    surprises = res.get("earningsSurprises") or []

    def _pill(text: str, fg: str, bg: str) -> str:
        return f'<span class="sr-lab-badge" style="color:{fg};background:{bg};">{html.escape(text)}</span>'

    # ---- Card 1: 1. 하락 원인 · 맥락 ----
    last_surp = _num(surprises[0].get("surprisePct")) if (surprises and isinstance(surprises[0], dict)) else None
    diff_dd = (dd - sec_avg_dd) if (dd is not None and sec_avg_dd is not None) else None
    if last_surp is not None and last_surp < -2.0:
        diag_lbl, diag_fg, diag_bg = "실적·뉴스 확인", "#8C3B32", "#F8ECE9"
        takeaway = f"최근 실적 서프라이즈({last_surp:+.1f}%) 부진이 섞여 있어 실적 회복 여부를 함께 보세요."
    elif dd is not None and dd > -8.0:
        diag_lbl, diag_fg, diag_bg = "낙폭 양호", "#23533A", "#E6F1EA"
        takeaway = "고점 대비 낙폭이 크지 않아 추격보다는 추세 유지 여부를 점검할 자리입니다."
    elif diff_dd is not None and diff_dd <= -6.0:
        diag_lbl, diag_fg, diag_bg = "섹터 대비 과대 낙폭", "#8C3B32", "#F8ECE9"
        takeaway = f"{sector_of(sym)} 평균보다 {abs(diff_dd):.1f}%p 더 빠져 개별 악재 여부를 먼저 확인하세요."
    elif diff_dd is not None and abs(diff_dd) <= 5.0:
        diag_lbl, diag_fg, diag_bg = "시장 동반 하락", "#7A5B1F", "#FBF3E0"
        takeaway = "섹터 평균과 비슷한 폭으로 조정받아 업종 심리 영향이 큰 흐름입니다."
    else:
        diag_lbl, diag_fg, diag_bg = "실적·뉴스 확인", "#7A5B1F", "#FBF3E0"
        takeaway = "실적 발표 내용과 최근 뉴스 촉매를 대조해 하락 원인을 구분하세요."

    dd_abs = abs(dd) if dd is not None else 0.0
    sec_abs = abs(sec_avg_dd) if sec_avg_dd is not None else 0.0
    mkt_abs = abs(mkt_dd) if mkt_dd is not None else 0.0
    dd_scale = max(dd_abs, sec_abs, mkt_abs, 20.0)
    dd_bar_w = min(100.0, dd_abs / dd_scale * 100.0) if dd is not None else 0.0
    sec_bar_w = min(100.0, sec_abs / dd_scale * 100.0) if sec_avg_dd is not None else 0.0
    mkt_bar_w = min(100.0, mkt_abs / dd_scale * 100.0) if mkt_dd is not None else 0.0

    if vr is None:
        vr_lbl, vr_fg, vr_bg, vr_fill, vr_w = "집계 없음", "#5F5B53", "#EFE9DE", "#BDB6A8", 0.0
    elif vr < 0.7:
        vr_lbl, vr_fg, vr_bg, vr_fill = "거래 한산", "#5F5B53", "#EFE9DE", "#9FA6A1"
        vr_w = max(4.0, min(100.0, vr / 2.0 * 100.0))
    elif vr <= 1.3:
        vr_lbl, vr_fg, vr_bg, vr_fill = "보통 수준", "#23533A", "#E6F1EA", "#2C6E49"
        vr_w = max(4.0, min(100.0, vr / 2.0 * 100.0))
    else:
        vr_lbl, vr_fg, vr_bg, vr_fill = "거래 활발", "#8C3B32", "#F8ECE9", "#9E3E2E"
        vr_w = max(4.0, min(100.0, vr / 2.0 * 100.0))

    raw_surp = res.get("earnings_surprises") or res.get("earningsSurprises") or []
    surp_chips: list[str] = []
    for idx, sitem in enumerate(raw_surp[:4]):
        if not isinstance(sitem, dict):
            continue
        spct = _num(sitem.get("surprisePct") if sitem.get("surprisePct") is not None else sitem.get("surprise_pct"))
        slbl = str(sitem.get("quarter") or sitem.get("period") or sitem.get("date") or f"직전 {idx + 1}분기").strip()
        if len(slbl) > 10:
            slbl = slbl[:10]
        if spct is None:
            continue
        s_fg, s_bg, s_bd = ("#23533A", "#E6F1EA", "#C7E0D1") if spct >= 0 else ("#8C3B32", "#F8ECE9", "#E8CBC5")
        surp_chips.append(
            f'<div class="sr-surp-chip" style="background:{s_bg};border-color:{s_bd};">'
            f'<div class="sr-surp-k">{html.escape(slbl)}</div>'
            f'<div class="sr-surp-v" style="color:{s_fg};">{spct:+.1f}%</div></div>'
        )
    if surp_chips:
        surp_html = (
            f'<div style="font-size:11.5px;font-weight:600;color:{INK_CHARCOAL};margin:6px 0 3px 0;">최근 4분기 실적 서프라이즈</div>'
            f'<div class="sr-surp-grid">{"".join(surp_chips)}</div>'
        )
    else:
        surp_html = (
            f'<div style="font-size:11.5px;font-weight:600;color:{INK_CHARCOAL};margin:6px 0 3px 0;">최근 4분기 실적 서프라이즈</div>'
            f'<div class="sr-takeaway-box" style="padding:6px 10px;font-size:11.5px;color:{TEXT_MUTED};margin-bottom:8px;">집계 없음</div>'
        )

    news_items = res.get("news") or []
    news_cnt = len(news_items)
    mini_news_rows: list[str] = []
    for nitem in news_items[:2]:
        if not isinstance(nitem, dict):
            continue
        ntitle = str(nitem.get("title") or "").strip()
        nlink = str(nitem.get("link") or nitem.get("url") or "").strip()
        if not ntitle:
            continue
        short_title = ntitle if len(ntitle) <= 44 else (ntitle[:43] + "…")
        link_html = (
            f'<a class="sr-mini-news-a" href="{html.escape(nlink)}" target="_blank" rel="noopener">열기</a>'
            if nlink.startswith(("http://", "https://"))
            else ""
        )
        mini_news_rows.append(
            f'<div class="sr-mini-news-row"><span class="sr-mini-news-t" title="{html.escape(ntitle)}">{html.escape(short_title)}</span>{link_html}</div>'
        )
    mini_news_html = f'<div class="sr-mini-news">{"".join(mini_news_rows)}</div>' if mini_news_rows else ""

    news_chip = f"공시·뉴스 {news_cnt}건 확인" if news_cnt > 0 else "하단 SEC 공시·뉴스 확인"
    dd_diff_txt = f"섹터 대비 {diff_dd:+.1f}%p" if diff_dd is not None else "섹터 비교 없음"
    mkt_bar_html = (
        f'<div class="sr-hbar-group">'
        f'<div class="sr-hbar-head"><span class="sr-hbar-lbl">{html.escape(mkt_label)}</span><span class="sr-hbar-val" style="color:#5B6770;">{_fmt_pct(mkt_dd)}</span></div>'
        f'<div class="sr-hbar-track"><div class="sr-hbar-fill" style="width:{mkt_bar_w:.1f}%;background:#8D99A6;"></div></div>'
        f'</div>'
    ) if mkt_dd is not None else ""

    p1 = (
        f'<div class="sr-bento sr-lab-pillar">'
        f'<div class="sr-bento-title"><span>1. 하락 원인 · 맥락</span>{_pill(diag_lbl, diag_fg, diag_bg)}</div>'
        f'<div class="sr-hbar-group">'
        f'<div class="sr-hbar-head"><span class="sr-hbar-lbl">종목 52주 낙폭</span><span class="sr-hbar-val" style="color:#9E3E2E;">{_fmt_pct(dd)}</span></div>'
        f'<div class="sr-hbar-track"><div class="sr-hbar-fill" style="width:{dd_bar_w:.1f}%;background:#9E3E2E;"></div></div>'
        f'</div>'
        f'<div class="sr-hbar-group">'
        f'<div class="sr-hbar-head"><span class="sr-hbar-lbl">{html.escape(sector_of(sym))} 섹터 평균</span><span class="sr-hbar-val" style="color:#6E685E;">{_fmt_pct(sec_avg_dd)}</span></div>'
        f'<div class="sr-hbar-track"><div class="sr-hbar-fill" style="width:{sec_bar_w:.1f}%;background:#C7BFB0;"></div></div>'
        f'<div class="sr-hbar-sub">{html.escape(dd_diff_txt)}</div>'
        f'</div>'
        f'{mkt_bar_html}'
        f'<div class="sr-hbar-group" style="margin-top:4px;">'
        f'<div class="sr-hbar-head"><span class="sr-hbar-lbl">20일 거래량</span>'
        f'<span style="display:inline-flex;align-items:center;gap:6px;"><span class="sr-hbar-val">{f"{vr:.2f}배" if vr is not None else "집계 없음"}</span>{_pill(vr_lbl, vr_fg, vr_bg)}</span></div>'
        f'<div class="sr-hbar-track"><div class="sr-hbar-fill" style="width:{vr_w:.1f}%;background:{vr_fill};"></div></div>'
        f'<div class="sr-vol-scale"><span>0배</span><span>0.7 한산</span><span>1.3 활발</span><span>2.0배+</span></div>'
        f'</div>'
        f'{surp_html}'
        f'{mini_news_html}'
        f'<div class="sr-lab-pillar-foot">'
        f'<div class="sr-takeaway-box">{html.escape(takeaway)}</div>'
        f'<div class="sr-chip-row"><span class="sr-pill-chip">{html.escape(news_chip)}</span></div>'
        f'</div></div>'
    )

    # ---- Card 2: 2. 기업 기초 체력 (D13 적용) ----
    rev_g = _num(res.get("revenueGrowth"))
    op_m = _num(res.get("operatingMargins"))
    pf_m = _num(res.get("profitMargins"))
    t_eps, f_eps = _num(res.get("trailingEps")), _num(res.get("forwardEps"))
    eps_txt = (
        f"${t_eps:.2f} → ${f_eps:.2f}"
        if (t_eps is not None and f_eps is not None)
        else (f"${t_eps:.2f}" if t_eps is not None else "집계 없음")
    )
    rev_color = "#23533A" if (rev_g is not None and rev_g > 0) else ("#9E3E2E" if (rev_g is not None and rev_g < 0) else INK_CHARCOAL)
    op_color = "#23533A" if (op_m is not None and op_m >= 0.15) else ("#9E3E2E" if (op_m is not None and op_m < 0) else INK_CHARCOAL)
    pf_color = "#23533A" if (pf_m is not None and pf_m >= 0.10) else ("#9E3E2E" if (pf_m is not None and pf_m < 0) else INK_CHARCOAL)

    cr = _num(res.get("currentRatio"))
    if cr is None:
        cr_lbl, cr_fg, cr_bg, cr_fill, cr_w = "집계 없음", "#5F5B53", "#EFE9DE", "#BDB6A8", 0.0
    elif cr >= 1.5:
        cr_lbl, cr_fg, cr_bg, cr_fill = "양호", "#23533A", "#E6F1EA", "#2C6E49"
        cr_w = min(100.0, cr / 3.0 * 100.0)
    elif cr >= 1.0:
        cr_lbl, cr_fg, cr_bg, cr_fill = "보통", "#7A5B1F", "#FBF3E0", "#B38A2E"
        cr_w = min(100.0, cr / 3.0 * 100.0)
    else:
        cr_lbl, cr_fg, cr_bg, cr_fill = "주의", "#8C3B32", "#F8ECE9", "#9E3E2E"
        cr_w = min(100.0, cr / 3.0 * 100.0)

    dte = _num(res.get("debtToEquity"))
    if dte is None:
        de_lbl, de_fg, de_bg, de_fill, de_w = "집계 없음", "#5F5B53", "#EFE9DE", "#BDB6A8", 0.0
    elif dte <= 80.0:
        de_lbl, de_fg, de_bg, de_fill = "안정", "#23533A", "#E6F1EA", "#2C6E49"
        de_w = min(100.0, dte / 250.0 * 100.0)
    elif dte <= 150.0:
        de_lbl, de_fg, de_bg, de_fill = "보통", "#7A5B1F", "#FBF3E0", "#B38A2E"
        de_w = min(100.0, dte / 250.0 * 100.0)
    else:
        de_lbl, de_fg, de_bg, de_fill = "높음", "#8C3B32", "#F8ECE9", "#9E3E2E"
        de_w = min(100.0, dte / 250.0 * 100.0)

    fcf = _num(res.get("freeCashflow"))
    mcap = _num(res.get("marketCap"))
    fcf_yield = (fcf / mcap * 100.0) if (fcf is not None and mcap and mcap > 0) else None
    shares = _num(res.get("sharesOutstanding"))
    shares_txt = f"{shares / 1e9:.2f}B주" if (shares is not None and shares >= 1e9) else (f"{shares / 1e6:.1f}M주" if shares is not None else "집계 없음")

    p2_extra_bars: list[str] = []
    roe = _num(res.get("returnOnEquity") if res.get("returnOnEquity") is not None else res.get("roe"))
    roe_pct: float | None = None
    if roe is not None:
        roe_pct = roe * 100.0 if abs(roe) <= 3.0 else roe
        if roe_pct >= 20.0:
            re_lbl, re_fg, re_bg, re_fill = "우수", "#23533A", "#E6F1EA", "#2C6E49"
        elif roe_pct >= 10.0:
            re_lbl, re_fg, re_bg, re_fill = "양호", "#7A5B1F", "#FBF3E0", "#B38A2E"
        else:
            re_lbl, re_fg, re_bg, re_fill = "보통", "#5F5B53", "#EFE9DE", "#9FA6A1"
        re_w = min(100.0, max(4.0, roe_pct / 40.0 * 100.0)) if roe_pct > 0 else 0.0
        p2_extra_bars.append(
            f'<div class="sr-hbar-group">'
            f'<div class="sr-hbar-head"><span class="sr-hbar-lbl">ROE (자기자본이익률)</span>'
            f'<span style="display:inline-flex;align-items:center;gap:6px;"><span class="sr-hbar-val">{roe_pct:.1f}%</span>{_pill(re_lbl, re_fg, re_bg)}</span></div>'
            f'<div class="sr-hbar-track"><div class="sr-hbar-fill" style="width:{re_w:.1f}%;background:{re_fill};"></div></div>'
            f'<div class="sr-hbar-sub">내 돈으로 낸 수익률 · 높을수록 효율적</div>'
            f'</div>'
        )

    roa = _num(res.get("returnOnAssets") if res.get("returnOnAssets") is not None else res.get("roa"))
    roa_pct: float | None = None
    if roa is not None:
        roa_pct = roa * 100.0 if abs(roa) <= 3.0 else roa
        if roa_pct >= 10.0:
            ra_lbl, ra_fg, ra_bg, ra_fill = "우수", "#23533A", "#E6F1EA", "#2C6E49"
        elif roa_pct >= 4.0:
            ra_lbl, ra_fg, ra_bg, ra_fill = "양호", "#7A5B1F", "#FBF3E0", "#B38A2E"
        else:
            ra_lbl, ra_fg, ra_bg, ra_fill = "보통", "#5F5B53", "#EFE9DE", "#9FA6A1"
        ra_w = min(100.0, max(4.0, roa_pct / 20.0 * 100.0)) if roa_pct > 0 else 0.0
        p2_extra_bars.append(
            f'<div class="sr-hbar-group">'
            f'<div class="sr-hbar-head"><span class="sr-hbar-lbl">ROA (총자산이익률)</span>'
            f'<span style="display:inline-flex;align-items:center;gap:6px;"><span class="sr-hbar-val">{roa_pct:.1f}%</span>{_pill(ra_lbl, ra_fg, ra_bg)}</span></div>'
            f'<div class="sr-hbar-track"><div class="sr-hbar-fill" style="width:{ra_w:.1f}%;background:{ra_fill};"></div></div>'
            f'<div class="sr-hbar-sub">총자산 대비 이익 창출 힘</div>'
            f'</div>'
        )

    if fcf_yield is not None:
        if fcf_yield >= 5.0:
            fy_lbl, fy_fg, fy_bg, fy_fill = "탄탄", "#23533A", "#E6F1EA", "#2C6E49"
        elif fcf_yield >= 2.0:
            fy_lbl, fy_fg, fy_bg, fy_fill = "무난", "#7A5B1F", "#FBF3E0", "#B38A2E"
        else:
            fy_lbl, fy_fg, fy_bg, fy_fill = "낮음", "#8C3B32", "#F8ECE9", "#9E3E2E"
        fy_w = min(100.0, max(4.0, fcf_yield / 10.0 * 100.0)) if fcf_yield > 0 else 0.0
        p2_extra_bars.append(
            f'<div class="sr-hbar-group">'
            f'<div class="sr-hbar-head"><span class="sr-hbar-lbl">FCF 수익률</span>'
            f'<span style="display:inline-flex;align-items:center;gap:6px;"><span class="sr-hbar-val">{fcf_yield:.1f}%</span>{_pill(fy_lbl, fy_fg, fy_bg)}</span></div>'
            f'<div class="sr-hbar-track"><div class="sr-hbar-fill" style="width:{fy_w:.1f}%;background:{fy_fill};"></div></div>'
            f'</div>'
        )

    good_signals = 0
    if rev_g is not None and rev_g > 0:
        good_signals += 1
    if op_m is not None and op_m >= 0.15:
        good_signals += 1
    if cr is not None and cr >= 1.2:
        good_signals += 1
    if dte is not None and dte <= 100.0:
        good_signals += 1
    if fcf_yield is not None and fcf_yield >= 3.0:
        good_signals += 1
    if good_signals >= 4:
        p2_takeaway = "기초 체력 진단: 성장성·수익성·재무 여력이 전반적으로 탄탄한 편입니다."
    elif good_signals >= 2:
        p2_takeaway = "기초 체력 진단: 핵심 지표는 무난하나 부채·현금흐름 세부 수치를 함께 점검하세요."
    else:
        p2_takeaway = "기초 체력 진단: 수익성 또는 재무 여력이 약한 구간이 있어 보수적 확인이 필요합니다."

    p2_chips = [
        f'<span class="sr-pill-chip">FCF {html.escape(_fmt_krw_usd_compact(fcf, currency, usd_krw))} ({_fmt_pct(fcf_yield)})</span>',
        f'<span class="sr-pill-chip">발행주식수 {html.escape(shares_txt)}</span>',
    ]
    if _has_dividend(res, today_date=today_date):
        div_y = _num(res.get("dividendYield"))
        ex_lbl, ex_kind = _d_day_label(res.get("exDividendDate"), prefix="배당락일", today_date=today_date)
        div_parts = []
        if div_y is not None and div_y > 0:
            div_parts.append(f"배당 {div_y * 100:.2f}%")
        if ex_kind != "none" and ex_lbl:
            div_parts.append(ex_lbl)
        if div_parts:
            p2_chips.append(f'<span class="sr-pill-chip" style="background:#E6F1EA;border-color:#C7E0D1;color:#23533A;">{html.escape(" · ".join(div_parts))}</span>')

    p2 = (
        f'<div class="sr-bento sr-lab-pillar">'
        f'<div class="sr-bento-title"><span>2. 기업 기초 체력</span><span class="sr-bento-sub">성장 · 수익성 · 재무 안정성</span></div>'
        f'<div class="sr-kpi-grid-2x2">'
        f'<div class="sr-kpi-tile"><div class="sr-kpi-tile-lbl">매출 성장</div><div class="sr-kpi-tile-val" style="color:{rev_color};">{_fmt_pct(rev_g * 100 if rev_g is not None else None, signed=True)}</div></div>'
        f'<div class="sr-kpi-tile"><div class="sr-kpi-tile-lbl">영업이익률</div><div class="sr-kpi-tile-val" style="color:{op_color};">{_fmt_pct(op_m * 100 if op_m is not None else None)}</div></div>'
        f'<div class="sr-kpi-tile"><div class="sr-kpi-tile-lbl">순이익률</div><div class="sr-kpi-tile-val" style="color:{pf_color};">{_fmt_pct(pf_m * 100 if pf_m is not None else None)}</div></div>'
        f'<div class="sr-kpi-tile"><div class="sr-kpi-tile-lbl">EPS 흐름</div><div class="sr-kpi-tile-val" style="font-size:13.5px;">{html.escape(eps_txt)}</div></div>'
        f'</div>'
        f'<div class="sr-hbar-group">'
        f'<div class="sr-hbar-head"><span class="sr-hbar-lbl">유동비율</span>'
        f'<span style="display:inline-flex;align-items:center;gap:6px;"><span class="sr-hbar-val">{f"{cr:.2f}배" if cr is not None else "집계 없음"}</span>{_pill(cr_lbl, cr_fg, cr_bg)}</span></div>'
        f'<div class="sr-hbar-track"><div class="sr-hbar-fill" style="width:{cr_w:.1f}%;background:{cr_fill};"></div></div>'
        f'<div class="sr-hbar-sub">1년 내 갚을 빚 대비 현금 여력</div>'
        f'</div>'
        f'<div class="sr-hbar-group">'
        f'<div class="sr-hbar-head"><span class="sr-hbar-lbl">부채비율 (D/E)</span>'
        f'<span style="display:inline-flex;align-items:center;gap:6px;"><span class="sr-hbar-val">{f"{dte:.1f}%" if dte is not None else "집계 없음"}</span>{_pill(de_lbl, de_fg, de_bg)}</span></div>'
        f'<div class="sr-hbar-track"><div class="sr-hbar-fill" style="width:{de_w:.1f}%;background:{de_fill};"></div></div>'
        f'<div class="sr-hbar-sub">낮을수록 안정적</div>'
        f'</div>'
        f'{"".join(p2_extra_bars)}'
        f'<div class="sr-lab-pillar-foot">'
        f'<div class="sr-takeaway-box">{html.escape(p2_takeaway)}</div>'
        f'<div class="sr-chip-row">{"".join(p2_chips)}</div>'
        f'</div></div>'
    )

    # ---- Card 3: 3. 가격 · 시장 기대치 (D12: 90일 제거, 텍스트 전용 밸류에이션) ----
    val_rows_html, raw_val_items = build_research_valuation_card_html(res, today_date=today_date)
    b_n, h_n, s_n = _num(res.get("analystBuy")), _num(res.get("analystHold")), _num(res.get("analystSell"))
    buy = int(b_n) if b_n is not None and b_n >= 0 else None
    hold = int(h_n) if h_n is not None and h_n >= 0 else None
    sell = int(s_n) if s_n is not None and s_n >= 0 else None
    tot_raw = _num(res.get("analystTotal"))
    cnt_raw = _num(res.get("analystCount"))
    total = int(tot_raw) if tot_raw is not None and tot_raw > 0 else (int(cnt_raw) if cnt_raw is not None and cnt_raw > 0 else None)
    if buy is not None and hold is not None and sell is not None and (buy + hold + sell) > 0:
        tot = buy + hold + sell
        bp, hp, sp = buy * 100.0 / tot, hold * 100.0 / tot, sell * 100.0 / tot
        cons_html = (
            f'<div class="sr-consensus-bar">'
            f'<div style="width:{bp:.1f}%;background:#2C6E49;"></div>'
            f'<div style="width:{hp:.1f}%;background:#BDB6A8;"></div>'
            f'<div style="width:{sp:.1f}%;background:#9E3E2E;"></div></div>'
            f'<div style="display:flex;justify-content:space-between;font-size:11.5px;font-weight:600;margin-bottom:8px;">'
            f'<span style="color:#23533A;">매수 {buy}명 ({bp:.0f}%)</span>'
            f'<span style="color:#5F5B53;">보유 {hold}명 ({hp:.0f}%)</span>'
            f'<span style="color:#8C3B32;">매도 {sell}명 ({sp:.0f}%)</span></div>'
        )
    else:
        cons_html = '<div class="sr-muted" style="font-size:12px;margin:4px 0 8px 0;">애널리스트 의견: 집계 없음</div>'

    t_low, t_mean, t_high = _num(res.get("targetLow")), _num(res.get("targetMean")), _num(res.get("targetHigh"))
    if price is not None and t_low is not None and t_high is not None and t_high > t_low:
        lo, hi = min(price, t_low), max(price, t_high)
        span = hi - lo if hi > lo else 1.0
        p_pos = (price - lo) / span * 100.0
        m_pos = (t_mean - lo) / span * 100.0 if t_mean is not None else None
        l_pos, h_pos = (t_low - lo) / span * 100.0, (t_high - lo) / span * 100.0
        mean_el = f'<div class="sr-range-mean" style="left:{m_pos:.1f}%;"></div>' if m_pos is not None else ""
        upside = ((t_mean / price - 1.0) * 100.0) if (t_mean is not None and price > 0) else None
        target_html = (
            f'<div style="margin:6px 0 8px 0;">'
            f'<div style="display:flex;justify-content:space-between;font-size:11.5px;color:{TEXT_MUTED};">'
            f'<span>시장 눈높이 막대 ({html.escape(format_price(t_low, currency, usd_krw))} ~ {html.escape(format_price(t_high, currency, usd_krw))})</span>'
            f'<span>{f"평균 대비 <b>{upside:+.1f}%</b>" if upside is not None else ""}</span></div>'
            f'<div class="sr-range-track"><div class="sr-range-fill" style="left:{l_pos:.1f}%;width:{max(2.0, h_pos - l_pos):.1f}%;"></div>'
            f'{mean_el}<div class="sr-range-dot" style="left:{p_pos:.1f}%;"></div></div></div>'
        )
    else:
        target_html = '<div class="sr-muted" style="font-size:12px;margin-bottom:8px;">시장 눈높이 막대: 집계 없음</div>'

    u30, d30 = int(_num(res.get("upgrades30d")) or 0), int(_num(res.get("downgrades30d")) or 0)
    rec_est = trend.get("recovery_days_est")
    rec_txt = f"평균 약 {rec_est}거래일" if rec_est is not None else "이력 부족"

    p3 = (
        f'<div class="sr-bento sr-lab-pillar">'
        f'<div class="sr-bento-title"><span>3. 가격 · 시장 기대치</span><span class="sr-bento-sub">마우스 올리면 원본 수치</span></div>'
        f'{val_rows_html}'
        f'<div class="sr-lab-pillar-foot" style="border-top:1px solid #EFE9DE;margin-top:10px;padding-top:10px;">'
        f'<div style="display:flex;justify-content:space-between;font-size:12px;font-weight:700;color:{INK_CHARCOAL};margin-bottom:4px;">'
        f'<span>애널리스트 의견</span><span style="color:{TEXT_MUTED};font-weight:500;">{f"총 {total}명" if total else "집계 없음"}</span></div>'
        f'{cons_html}{target_html}'
        f'<div class="sr-mini-split">'
        f'<div class="sr-mini-stat"><div class="sr-mini-stat-k">최근 30일 상향 / 하향</div><div class="sr-mini-stat-v">{u30}건 / {d30}건</div></div>'
        f'<div class="sr-mini-stat"><div class="sr-mini-stat-k">회복 기간 (유사 낙폭)</div><div class="sr-mini-stat-v">{html.escape(rec_txt)}</div></div>'
        f'</div></div></div>'
    )

    # ---- Card 4: 4. 리스크 · 타이밍 (절대 변동성+MDD+베타 페어링, D13 적용) ----
    mdd = _num(trend.get("mdd_1y"))
    if mdd is None:
        mdd_lbl, mdd_fg, mdd_bg, mdd_fill, mdd_w = "집계 없음", "#5F5B53", "#EFE9DE", "#BDB6A8", 0.0
    elif mdd <= -30.0:
        mdd_lbl, mdd_fg, mdd_bg, mdd_fill = "높음", "#8C3B32", "#F8ECE9", "#9E3E2E"
        mdd_w = min(100.0, abs(mdd) / 60.0 * 100.0)
    elif mdd <= -18.0:
        mdd_lbl, mdd_fg, mdd_bg, mdd_fill = "보통", "#7A5B1F", "#FBF3E0", "#B38A2E"
        mdd_w = min(100.0, abs(mdd) / 60.0 * 100.0)
    else:
        mdd_lbl, mdd_fg, mdd_bg, mdd_fill = "양호", "#23533A", "#E6F1EA", "#2C6E49"
        mdd_w = min(100.0, abs(mdd) / 60.0 * 100.0)

    if vol20 is None:
        vl_lbl, vl_fg, vl_bg, vl_fill, vl_w = "집계 없음", "#5F5B53", "#EFE9DE", "#BDB6A8", 0.0
    elif vol20 >= 40.0:
        vl_lbl, vl_fg, vl_bg, vl_fill = "높음", "#8C3B32", "#F8ECE9", "#9E3E2E"
        vl_w = min(100.0, vol20 / 80.0 * 100.0)
    elif vol20 >= 25.0:
        vl_lbl, vl_fg, vl_bg, vl_fill = "보통", "#7A5B1F", "#FBF3E0", "#B38A2E"
        vl_w = min(100.0, vol20 / 80.0 * 100.0)
    else:
        vl_lbl, vl_fg, vl_bg, vl_fill = "안정", "#23533A", "#E6F1EA", "#2C6E49"
        vl_w = min(100.0, vol20 / 80.0 * 100.0)

    beta = _num(res.get("beta"))
    if beta is None:
        b_lbl, b_fg, b_bg, b_fill, b_w = "집계 없음", "#5F5B53", "#EFE9DE", "#BDB6A8", 0.0
    else:
        b_lbl = "시장 민감도"
        b_fg, b_bg, b_fill = ("#8C3B32", "#F8ECE9", "#9E3E2E") if beta >= 1.3 else ("#23533A", "#E6F1EA", "#2C6E49") if beta < 0.9 else ("#7A5B1F", "#FBF3E0", "#B38A2E")
        b_w = min(100.0, max(5.0, beta / 2.2 * 100.0))

    rsi = _num(trend.get("rsi14"))
    rsi_pos = min(100.0, max(0.0, rsi)) if rsi is not None else 50.0
    rsi_dot = f'<div class="sr-rsi-dot" style="left:{rsi_pos:.1f}%;"></div>' if rsi is not None else ""
    if rsi is None:
        rsi_zone, rsi_fg, rsi_bg = "집계 없음", "#5F5B53", "#EFE9DE"
    elif rsi <= 30.0:
        rsi_zone, rsi_fg, rsi_bg = "과매도", "#23533A", "#E6F1EA"
    elif rsi >= 70.0:
        rsi_zone, rsi_fg, rsi_bg = "과매수", "#8C3B32", "#F8ECE9"
    else:
        rsi_zone, rsi_fg, rsi_bg = "중립", "#7A5B1F", "#FBF3E0"

    knife = str(trend.get("knife_state") or "중립")
    if "칼날" in knife:
        k_fg, k_bg = "#8C3B32", "#F8ECE9"
    elif "안착" in knife or "상승" in knife:
        k_fg, k_bg = "#1F6F78", "#E3F2F3"
    else:
        k_fg, k_bg = "#7A5B1F", "#FBF3E0"

    ma_chip_html = []
    for w in (20, 60, 120, 200):
        gv = _num(trend.get("ma_gaps", {}).get(w))
        gc = "#23533A" if (gv is not None and gv >= 0) else ("#9E3E2E" if (gv is not None and gv < 0) else TEXT_MUTED)
        ma_chip_html.append(
            f'<div class="sr-ma-chip"><div class="sr-ma-chip-k">{w}일</div>'
            f'<div class="sr-ma-chip-v" style="color:{gc};">{_fmt_pct(gv, signed=True)}</div></div>'
        )

    earn_txt, _ = _d_day_label(res.get("nextEarningsDate"), prefix="실적", today_date=today_date)
    p4_chips = [f'<span class="sr-pill-chip">{html.escape(earn_txt)}</span>']
    if _has_dividend(res, today_date=today_date):
        ex_lbl, ex_kind = _d_day_label(res.get("exDividendDate"), prefix="배당락일", today_date=today_date)
        if ex_kind == "future" and ex_lbl:
            p4_chips.append(f'<span class="sr-pill-chip" style="background:#E6F1EA;border-color:#C7E0D1;color:#23533A;">{html.escape(ex_lbl)}</span>')

    short_pct = _num(res.get("shortPercentOfFloat"))
    short_ratio = _num(res.get("shortRatio"))
    if short_pct is not None and short_ratio is not None:
        short_chip = f"공매도 {short_pct * 100:.1f}% ({short_ratio:.1f}일)"
    elif short_pct is not None:
        short_chip = f"공매도 {short_pct * 100:.1f}%"
    else:
        short_chip = "공매도 집계 없음"
    p4_chips.append(f'<span class="sr-pill-chip">{html.escape(short_chip)}</span>')

    def _trend_cell(label: str, g_fast: float | None, g_slow: float | None) -> str:
        if g_fast is None and g_slow is None:
            return f'<div class="sr-trend-cell"><span class="sr-trend-dot" style="background:#BDB6A8;"></span><span>{label}: 집계 없음</span></div>'
        vals = [v for v in (g_fast, g_slow) if v is not None]
        if all(v >= 0 for v in vals):
            dot, st_txt = "#2C6E49", "상승" if label == "장기" else "반등"
        elif all(v < 0 for v in vals):
            dot, st_txt = "#9E3E2E", "하락 압력" if label == "장기" else "약세"
        else:
            dot, st_txt = "#B38A2E", "혼조"
        return f'<div class="sr-trend-cell"><span class="sr-trend-dot" style="background:{dot};"></span><span>{label}: {st_txt}</span></div>'

    ma_g = trend.get("ma_gaps", {})
    trend_3_html = (
        f'<div class="sr-trend-3">'
        f'{_trend_cell("단기", _num(ma_g.get(20)), _num(ma_g.get(60)))}'
        f'{_trend_cell("중기", _num(ma_g.get(60)), _num(ma_g.get(120)))}'
        f'{_trend_cell("장기", _num(ma_g.get(120)), _num(ma_g.get(200)))}'
        f'</div>'
    )

    peer_list: list[tuple[str, float]] = list(corr_peers) if corr_peers else (
        [(corr_sym, corr_val)] if (corr_sym and corr_val is not None) else []
    )
    corr_bars_html: list[str] = []
    for p_s, p_v in peer_list[:3]:
        if p_v >= 0.7:
            c_lbl, c_fg, c_bg, c_fill = "높은 겹침", "#8C3B32", "#F8ECE9", "#9E3E2E"
        elif p_v >= 0.4:
            c_lbl, c_fg, c_bg, c_fill = "보통 겹침", "#7A5B1F", "#FBF3E0", "#B38A2E"
        else:
            c_lbl, c_fg, c_bg, c_fill = "낮음", "#23533A", "#E6F1EA", "#2C6E49"
        cw = min(100.0, max(4.0, abs(p_v) * 100.0))
        corr_bars_html.append(
            f'<div class="sr-hbar-group" style="margin-bottom:6px;">'
            f'<div class="sr-hbar-head"><span class="sr-hbar-lbl" style="font-size:11.5px;">{html.escape(ko_name(p_s))} {p_v:.2f}</span>{_pill(c_lbl, c_fg, c_bg)}</div>'
            f'<div class="sr-hbar-track" style="height:7px;"><div class="sr-hbar-fill" style="width:{cw:.1f}%;background:{c_fill};"></div></div>'
            f'</div>'
        )
    if corr_bars_html:
        corr_section_html = (
            f'<div style="font-size:11px;font-weight:600;color:{TEXT_MUTED};margin-bottom:4px;">유사 움직임 스윙 후보 (상관계수 Top {len(corr_bars_html)})</div>'
            + "".join(corr_bars_html)
        )
    else:
        corr_section_html = (
            f'<div class="sr-hbar-group" style="margin-bottom:0;">'
            f'<div class="sr-hbar-head"><span class="sr-hbar-lbl" style="font-size:11.5px;">비교 이력 부족</span>{_pill("비교 부족", "#5F5B53", "#EFE9DE")}</div>'
            f'<div class="sr-hbar-track" style="height:7px;"><div class="sr-hbar-fill" style="width:0%;background:#BDB6A8;"></div></div>'
            f'</div>'
        )

    p4 = (
        f'<div class="sr-bento sr-lab-pillar">'
        f'<div class="sr-bento-title"><span>4. 리스크 · 타이밍</span>{_pill(knife, k_fg, k_bg)}</div>'
        f'<div class="sr-hbar-group">'
        f'<div class="sr-hbar-head"><span class="sr-hbar-lbl">1년 MDD</span>'
        f'<span style="display:inline-flex;align-items:center;gap:6px;"><span class="sr-hbar-val">{_fmt_pct(mdd)}</span>{_pill(mdd_lbl, mdd_fg, mdd_bg)}</span></div>'
        f'<div class="sr-hbar-track"><div class="sr-hbar-fill" style="width:{mdd_w:.1f}%;background:{mdd_fill};"></div></div>'
        f'</div>'
        f'<div class="sr-hbar-group">'
        f'<div class="sr-hbar-head"><span class="sr-hbar-lbl">20일 변동성</span>'
        f'<span style="display:inline-flex;align-items:center;gap:6px;"><span class="sr-hbar-val">{_fmt_pct(vol20)}</span>{_pill(vl_lbl, vl_fg, vl_bg)}</span></div>'
        f'<div class="sr-hbar-track"><div class="sr-hbar-fill" style="width:{vl_w:.1f}%;background:{vl_fill};"></div></div>'
        f'</div>'
        f'<div class="sr-hbar-group">'
        f'<div class="sr-hbar-head"><span class="sr-hbar-lbl">베타(β)</span>'
        f'<span style="display:inline-flex;align-items:center;gap:6px;"><span class="sr-hbar-val">{f"{beta:.2f}" if beta is not None else "집계 없음"}</span>{_pill(b_lbl, b_fg, b_bg)}</span></div>'
        f'<div class="sr-hbar-track"><div class="sr-hbar-fill" style="width:{b_w:.1f}%;background:{b_fill};"></div></div>'
        f'<div class="sr-hbar-sub">{html.escape("베타 집계 없음 — 1년 MDD·변동성으로 위험을 가늠하세요." if beta is None else ("시장보다 크게 출렁이는 편입니다. 하락장 낙폭을 함께 확인하세요." if beta >= 1.2 else ("시장과 비슷하게 움직입니다. 1년 MDD·변동성과 함께 보세요." if beta >= 0.8 else "베타만 낮아도 시장 전체 하락 시 변동성은 커질 수 있습니다.")))}</div>'
        f'</div>'
        f'<div class="sr-hbar-group" style="margin-bottom:6px;">'
        f'<div class="sr-hbar-head"><span class="sr-hbar-lbl">RSI(14)</span>'
        f'<span style="display:inline-flex;align-items:center;gap:6px;"><span class="sr-hbar-val">{f"{rsi:.1f}" if rsi is not None else "집계 없음"}</span>{_pill(rsi_zone, rsi_fg, rsi_bg)}</span></div>'
        f'<div class="sr-rsi-track"><div class="sr-rsi-seg-lo"></div><div class="sr-rsi-seg-mid"></div><div class="sr-rsi-seg-hi"></div>{rsi_dot}</div>'
        f'<div class="sr-vol-scale"><span>0 과매도</span><span>30</span><span>70</span><span>100 과매수</span></div>'
        f'</div>'
        f'<div class="sr-ma-chips">{"".join(ma_chip_html)}</div>'
        f'{trend_3_html}'
        f'<div class="sr-lab-pillar-foot">'
        f'<div class="sr-chip-row" style="margin-bottom:9px;">{"".join(p4_chips)}</div>'
        f'{corr_section_html}'
        f'</div></div>'
    )

    row1 = f'<div class="sr-lab-grid-2">{p1}{p2}</div>'
    row2 = f'<div class="sr-lab-grid-2">{p3}{p4}</div>'
    return row1, row2, raw_val_items

def build_lab_grid_items(
    mode_evals: list[dict[str, Any]],
    swing_syms: list[str],
    scope: str,
    expanded: bool = False,
    default_limit: int = 10,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """종목 연구소 옵션 B 격자 선택기용 항목(낙폭 깊은 순)과 스코프별 개수를 반환합니다."""
    by_sym: dict[str, dict[str, Any]] = {}
    for ev in mode_evals:
        if isinstance(ev, dict) and ev.get("symbol"):
            by_sym[str(ev["symbol"]).strip().upper()] = ev

    all_items: list[dict[str, Any]] = []
    for sym in swing_syms:
        ev = by_sym.get(sym, {})
        code = str(ev.get("decision") or "SKIP").upper()
        dd = _num(ev.get("drawdown_52w_pct"))
        dot = "●" if code == "PLAN_BUY" else ("○" if code == "CAPPED" else "·")
        dd_txt = f" {dd:.1f}%" if dd is not None else ""
        short_ko = ko_name(sym)[:6]
        all_items.append({
            "symbol": sym,
            "code": code,
            "dd": dd,
            "label": f"{dot} {short_ko}{dd_txt}",
            "tooltip": f"{ko_name(sym)} ({sym}) · {DECISION_KO.get(code, '관망')}{dd_txt}",
        })

    all_items.sort(key=lambda x: (x["dd"] is None, x["dd"] if x["dd"] is not None else 999.0))
    buy_items = [x for x in all_items if x["code"] == "PLAN_BUY"]
    cap_items = [x for x in all_items if x["code"] == "CAPPED"]
    counts = {"매수 검토": len(buy_items), "한도 보류": len(cap_items), "전체": len(all_items)}
    pool = buy_items if scope == "매수 검토" else (cap_items if scope == "한도 보류" else all_items)
    shown = pool if expanded else pool[:default_limit]
    return shown, counts


def _cb_set_lab_scope(new_scope: str) -> None:
    st.session_state["lab_scope"] = new_scope
    st.session_state["lab_grid_expanded"] = False


def _cb_toggle_lab_expand() -> None:
    st.session_state["lab_grid_expanded"] = not bool(st.session_state.get("lab_grid_expanded", False))


def _cb_pick_sym(s: str) -> None:
    st.session_state["v46_lab_sel"] = s


def render_research_lab_tab(bundle: dict[str, Any], currency: str) -> None:
    usd_krw = bundle.get("usd_krw")
    swing_syms = bundle["swing_symbols"]
    ind_df = bundle["indicators_df"]
    ohlcv_df = bundle["ohlcv_df"]
    filings_df = bundle["filings_df"]
    rule_comp = bundle.get("rule_comp")
    snap = bundle.get("research_snapshot") or {}

    if not swing_syms:
        st.info("민식이의 100 스윙 종목 목록이 없습니다.")
        return

    # 활성 전략 모드 동기화 (기본 균형형)
    active_mode = st.session_state.get("swing_strategy_mode", DEFAULT_STRATEGY_MODE)
    presets = resolve_strategy_presets(ind_df, swing_syms, rule_comp)
    active_preset = next((p for p in presets if p["mode"] == active_mode), presets[2] if len(presets) > 2 else presets[0])
    mode_evals = active_preset.get("evals") or []

    # 옵션 B 통합 시각 격자 선택기
    _, scope_counts = build_lab_grid_items(mode_evals, swing_syms, "전체", expanded=True)
    if "lab_scope" not in st.session_state or st.session_state["lab_scope"] not in ("매수 검토", "한도 보류", "전체"):
        st.session_state["lab_scope"] = "매수 검토" if scope_counts["매수 검토"] > 0 else "전체"
    if "lab_grid_expanded" not in st.session_state:
        st.session_state["lab_grid_expanded"] = False

    cur_scope = st.session_state["lab_scope"]
    is_exp = bool(st.session_state["lab_grid_expanded"])
    shown_items, scope_counts = build_lab_grid_items(mode_evals, swing_syms, cur_scope, expanded=is_exp, default_limit=10)
    scope_total = scope_counts[cur_scope]

    if "v46_lab_sel" not in st.session_state or st.session_state["v46_lab_sel"] not in swing_syms:
        st.session_state["v46_lab_sel"] = shown_items[0]["symbol"] if shown_items else swing_syms[0]

    with st.container():
        st.markdown('<span class="sr-lab-selector-marker"></span>', unsafe_allow_html=True)
        top_c1, top_c2, top_c3, top_sp, top_tog = st.columns([1.25, 1.25, 1.15, 1.6, 1.45], vertical_alignment="center")
        with top_c1:
            st.button(f"매수 검토 ({scope_counts['매수 검토']})", key="v463_sc_buy", type="primary" if cur_scope == "매수 검토" else "secondary", on_click=_cb_set_lab_scope, args=("매수 검토",), use_container_width=True)
        with top_c2:
            st.button(f"한도 보류 ({scope_counts['한도 보류']})", key="v463_sc_cap", type="primary" if cur_scope == "한도 보류" else "secondary", on_click=_cb_set_lab_scope, args=("한도 보류",), use_container_width=True)
        with top_c3:
            st.button(f"전체 ({scope_counts['전체']})", key="v463_sc_all", type="primary" if cur_scope == "전체" else "secondary", on_click=_cb_set_lab_scope, args=("전체",), use_container_width=True)
        with top_tog:
            if scope_total > 10:
                tog_lbl = "2줄만 보기 ▲" if is_exp else f"전체 펼치기 ({scope_total}개) ▼"
                st.button(tog_lbl, key="v463_sc_tog", type="secondary", on_click=_cb_toggle_lab_expand, use_container_width=True)

        if not shown_items:
            st.caption(f"현재 '{cur_scope}' 범위에 해당하는 종목이 없습니다.")
        else:
            for r_start in range(0, len(shown_items), 5):
                row_items = shown_items[r_start:r_start + 5]
                g_cols = st.columns(5, gap="small")
                for ci, item in enumerate(row_items):
                    with g_cols[ci]:
                        st.button(
                            item["label"],
                            key=f"v463_grid_{r_start + ci}",
                            type="primary" if st.session_state["v46_lab_sel"] == item["symbol"] else "secondary",
                            on_click=_cb_pick_sym,
                            args=(item["symbol"],),
                            help=item["tooltip"],
                            use_container_width=True,
                        )

    sym = st.session_state["v46_lab_sel"]
    res = _get_symbol_research(bundle, sym)
    if not snap.get("symbols"):
        st.caption("아직 무료 리서치 스냅샷(yfinance)이 수집되지 않았습니다. GitHub Actions 실행 후 자동으로 채워지며, 시세·추세·섹터·공시는 지금 바로 확인할 수 있습니다.")

    # 지표 행 & 섹터 평균 낙폭
    ind_row: dict[str, Any] = {}
    sec_avg_dd: float | None = None
    mkt_dd: float | None = None
    mkt_label = "시장(스윙 100 중앙값)"
    if not ind_df.empty and "symbol" in ind_df.columns:
        all_ind = ind_df.copy()
        all_ind["_sym_u"] = all_ind["symbol"].astype(str).str.strip().str.upper()
        if "drawdown_52w_pct" in all_ind.columns:
            iwm_m = all_ind[all_ind["_sym_u"] == "IWM"]
            if not iwm_m.empty:
                iwm_val = pd.to_numeric(iwm_m["drawdown_52w_pct"], errors="coerce").dropna()
                if not iwm_val.empty:
                    mkt_dd = float(iwm_val.iloc[0])
                    mkt_label = "시장(IWM)"
        sw_df = all_ind[all_ind["_sym_u"].isin(set(swing_syms))].copy()
        sw_df["symbol"] = sw_df["_sym_u"]
        match = sw_df[sw_df["symbol"] == sym]
        if not match.empty:
            ind_row = match.iloc[0].to_dict()
        sec_df = sw_df[sw_df["symbol"].map(sector_of) == sector_of(sym)]
        if not sec_df.empty and "drawdown_52w_pct" in sec_df.columns:
            vdd = pd.to_numeric(sec_df["drawdown_52w_pct"], errors="coerce").dropna()
            if not vdd.empty:
                sec_avg_dd = float(vdd.mean())
        if mkt_dd is None and not sw_df.empty and "drawdown_52w_pct" in sw_df.columns:
            mdd_all = pd.to_numeric(sw_df["drawdown_52w_pct"], errors="coerce").dropna()
            if not mdd_all.empty:
                mkt_dd = float(mdd_all.median())
                mkt_label = "시장(스윙 100 중앙값)"

    trend = _compute_trend_metrics(ohlcv_df, sym)
    top_candidates = [r["symbol"] for r in mode_evals if r.get("decision") in {"PLAN_BUY", "CAPPED"}][:15]
    corr_peers = _compute_top_peer_correlations(ohlcv_df, sym, top_candidates, top_n=3)
    corr_sym, corr_val = corr_peers[0] if corr_peers else (None, None)

    # 1) 요약 헤더 카드
    st.markdown(build_research_summary_header_html(sym, ind_row, res, trend, currency, usd_krw), unsafe_allow_html=True)

    # 2) 핵심 강점 · 주의점 요약 (50/50)
    st.markdown(build_strengths_cautions_html(sym, ind_row, res, trend, sec_avg_dd, corr_sym, corr_val), unsafe_allow_html=True)

    # 3) 4대 시각형 Bento 필러 카드 (2x2 Grid)
    row1_html, row2_html, raw_val_items = build_pillar_cards_html(
        sym, ind_row, res, trend, sec_avg_dd, currency, usd_krw,
        corr_sym=corr_sym, corr_val=corr_val,
        mkt_dd=mkt_dd, mkt_label=mkt_label, corr_peers=corr_peers,
    )
    st.markdown(row1_html, unsafe_allow_html=True)
    st.markdown(row2_html, unsafe_allow_html=True)

    # 4) 원본 수치 보기 (접이식)
    with st.expander("원본 수치 보기 (밸류에이션 · 배당)", expanded=False):
        kv_rows = "".join(f'<div class="sr-lab-kv"><span class="sr-lab-k">{html.escape(k)}</span><span class="sr-lab-v">{html.escape(v)}</span></div>' for k, v in raw_val_items)
        st.markdown(f'<div class="sr-bento">{kv_rows}</div>', unsafe_allow_html=True)

    # 5) 공시 · 뉴스 원문
    news_rows = []
    if filings_df is not None and not filings_df.empty and "symbol" in filings_df.columns:
        sf = filings_df[filings_df["symbol"].astype(str).str.strip().str.upper() == sym].head(3)
        for _, frow in sf.iterrows():
            f_url = str(frow.get("filing_url") or frow.get("url") or "").strip()
            f_form = str(frow.get("form") or "공시").strip()
            f_dt = str(frow.get("filing_date") or "").strip()
            link_el = f'<a class="sr-open-link" href="{html.escape(f_url)}" target="_blank" rel="noopener">열기</a>' if f_url.startswith(("http://", "https://")) else ""
            news_rows.append(
                f'<div class="sr-news-row"><div><div class="sr-news-title">[SEC {html.escape(f_form)}] {ko_name(sym)} 공시</div>'
                f'<div class="sr-news-meta">{html.escape(f_dt)}</div></div>{link_el}</div>'
            )
    for nitem in (res.get("news") or [])[:5]:
        if not isinstance(nitem, dict):
            continue
        ntitle = str(nitem.get("title") or "").strip()
        nlink = str(nitem.get("link") or "").strip()
        npub = str(nitem.get("publisher") or "").strip()
        ndt = str(nitem.get("published") or "").strip()
        if ntitle and nlink.startswith(("http://", "https://")):
            news_rows.append(
                f'<div class="sr-news-row"><div><div class="sr-news-title">{html.escape(ntitle)}</div>'
                f'<div class="sr-news-meta">{html.escape(npub)} · {html.escape(ndt)}</div></div>'
                f'<a class="sr-open-link" href="{html.escape(nlink)}" target="_blank" rel="noopener">열기</a></div>'
            )
    feed_html = "".join(news_rows) if news_rows else '<div class="sr-muted" style="font-size:13px;">표시할 공시·뉴스 원문이 없습니다.</div>'
    st.markdown(f'<div class="sr-bento" style="margin-bottom:14px;"><div class="sr-bento-title"><span>공시 · 뉴스 원문</span><span class="sr-bento-sub">SEC · yfinance</span></div>{feed_html}</div>', unsafe_allow_html=True)

    # 6) 같은 섹터 비교 (3종목)
    peers = [s for s in swing_syms if s != sym and sector_of(s) == sector_of(sym)]
    eval_map = {r["symbol"]: DECISION_KO.get(str(r.get("decision", "")).upper(), "관망") for r in mode_evals}
    peer_rows = []
    if not ind_df.empty and "symbol" in ind_df.columns:
        sw_lu = ind_df[ind_df["symbol"].astype(str).str.strip().str.upper().isin(set(peers))].copy()
        sw_lu["symbol"] = sw_lu["symbol"].astype(str).str.strip().str.upper()
        cur_dd = _num(ind_row.get("drawdown_52w_pct")) or 0.0
        sw_lu["_dist"] = (pd.to_numeric(sw_lu["drawdown_52w_pct"], errors="coerce").fillna(0.0) - cur_dd).abs()
        for _, pr in sw_lu.sort_values("_dist").head(3).iterrows():
            ps = str(pr["symbol"])
            pp = _num(pr.get("close"))
            pdd = _num(pr.get("drawdown_52w_pct"))
            pres = _get_symbol_research(bundle, ps)
            ptm = _num(pres.get("targetMean"))
            pup = ((ptm / pp - 1.0) * 100.0) if (ptm is not None and pp and pp > 0) else None
            peer_rows.append(
                f'<tr><td>{ko_span(ps, bold=True)}</td>'
                f'<td class="num">{html.escape(format_price(pp, currency, usd_krw))}</td>'
                f'<td class="num">{f"{pdd:.1f}%" if pdd is not None else "-"}</td>'
                f'<td class="ctr">{pill_html(eval_map.get(ps, "관망"))}</td>'
                f'<td class="num">{_fmt_pct(pup, signed=True)}</td></tr>'
            )
    if peer_rows:
        st.markdown(
            f'<div class="sr-table-card"><div class="sr-bento-title" style="padding:14px 16px 6px 16px;">'
            f'<span>같은 섹터 비교 (3종목)</span><span class="sr-bento-sub">{html.escape(sector_of(sym))}</span></div>'
            f'<table class="sr-table"><thead><tr><th>종목</th><th class="num">현재가</th><th class="num">52주 낙폭</th><th class="ctr">{html.escape(active_mode)} 판정</th><th class="num">목표가 여력</th></tr></thead>'
            f'<tbody>{"".join(peer_rows)}</tbody></table></div>',
            unsafe_allow_html=True,
        )

CHART_QUESTIONS = [
    "지금 싸졌나?",
    "떨어지는 칼날인가?",
    "평소보다 깊은 조정인가?",
    "종목끼리 너무 겹치나?",
    "시장 대비 누가 버티나?",
]


def _cb_set_chart_mode(q_label: str) -> None:
    st.session_state["v46_chart_mode"] = q_label


def _get_active_strategy_info(bundle: dict[str, Any]) -> tuple[str, float, int, str, dict[str, dict[str, Any]]]:
    """활성 전략 모드(기본 균형형)와 스윙 전체 실시간 판정 맵을 반환합니다."""
    presets_by_mode = {p["mode"]: p for p in STRATEGY_DEFAULTS} if "STRATEGY_DEFAULTS" in globals() else {}
    default_mode = DEFAULT_STRATEGY_MODE if "DEFAULT_STRATEGY_MODE" in globals() else "균형형"
    mode = st.session_state.get("swing_strategy_mode", default_mode)
    if mode not in presets_by_mode:
        mode = default_mode if default_mode in presets_by_mode else "균형형"
    p_info = presets_by_mode.get(mode, {"mode": "균형형", "dd": -12.5, "cap": 4, "accent": "#1F6F78"})
    dd_thr = float(p_info["dd"])
    daily_cap = int(p_info["cap"])
    accent = str(p_info.get("accent") or "#1F6F78")
    evals = evaluate_swing_for_strategy(bundle.get("indicators_df"), bundle.get("swing_symbols") or [], dd_thr, daily_cap)
    eval_map = {r["symbol"]: r for r in evals if isinstance(r, dict) and r.get("symbol")}
    return mode, dd_thr, daily_cap, accent, eval_map


def _cb_jump_to_lab(symbol: str) -> None:
    """실제 콜백: 선택 종목을 종목 연구소에 세팅하고 즉시 탭 이동합니다."""
    sym = str(symbol or "").strip().upper()
    if sym:
        st.session_state["v46_lab_sel"] = sym
        st.session_state["v42_active_tab"] = "종목 연구소"


def _cb_set_chart_color(val: str) -> None:
    st.session_state["v50_chart_color"] = val


def _cb_set_chart_labels(val: str) -> None:
    st.session_state["v50_chart_labels"] = val


def _cb_set_ledger_sort(val: str) -> None:
    st.session_state["v50_ledger_sort"] = val


def _cb_toggle_ledger_only() -> None:
    st.session_state["v50_ledger_only"] = not bool(st.session_state.get("v50_ledger_only", False))


def _cb_toggle_ledger_all() -> None:
    st.session_state["v50_ledger_all"] = not bool(st.session_state.get("v50_ledger_all", False))


def _verdict_badge_style(code: str) -> tuple[str, str, str]:
    c = str(code or "SKIP").upper()
    if c == "PLAN_BUY":
        return "매수 검토", "#23533A", "#E6F1EA"
    if c == "CAPPED":
        return "한도 보류", "#7A5B1F", "#FBF3E0"
    if c in {"BLOCKED", "NO_DATA"}:
        return "제외", "#8C3B32", "#F8ECE9"
    return "관망", "#554F46", "#EFE9DE"


def _compute_scatter_metrics_from_ohlcv(ohlcv_df: pd.DataFrame, syms: list[str]) -> pd.DataFrame:
    """OHLCV로부터 RSI(14), 20일 수익률, 60일 수익률, 1년 평균 낙폭을 안전하게 산출합니다."""
    if ohlcv_df is None or ohlcv_df.empty or not {"symbol", "date", "close"}.issubset(ohlcv_df.columns):
        return pd.DataFrame()
    sym_set = {str(s).strip().upper() for s in syms}
    sub = ohlcv_df[ohlcv_df["symbol"].astype(str).str.strip().str.upper().isin(sym_set)].copy()
    if sub.empty:
        return pd.DataFrame()
    sub["symbol"] = sub["symbol"].astype(str).str.strip().str.upper()
    sub = sub.sort_values(["symbol", "date"])
    rows: list[dict[str, Any]] = []
    for sym, grp in sub.groupby("symbol"):
        closes = pd.to_numeric(grp["close"], errors="coerce").dropna().values
        if len(closes) < 22:
            continue
        cur = float(closes[-1])
        ret20 = ((cur / float(closes[-21])) - 1.0) * 100.0 if closes[-21] > 0 else None
        ret60 = ((cur / float(closes[-61])) - 1.0) * 100.0 if len(closes) >= 61 and closes[-61] > 0 else None
        # RSI(14)
        deltas = np.diff(closes[-30:]) if len(closes) >= 16 else np.diff(closes)
        gains = np.where(deltas > 0, deltas, 0.0)
        losses = np.where(deltas < 0, -deltas, 0.0)
        avg_g = float(np.mean(gains[-14:])) if len(gains) >= 14 else float(np.mean(gains))
        avg_l = float(np.mean(losses[-14:])) if len(losses) >= 14 else float(np.mean(losses))
        rsi = 100.0 if (avg_l == 0 and avg_g > 0) else (50.0 if avg_l == 0 else (100.0 - (100.0 / (1.0 + avg_g / avg_l))))
        # 1y average drawdown
        tail = closes[-252:]
        peak = np.maximum.accumulate(tail)
        dd_series = np.where(peak > 0, (tail / peak - 1.0) * 100.0, 0.0)
        avg_dd = float(np.mean(dd_series))
        cur_dd = float(dd_series[-1])
        rows.append({
            "symbol": sym,
            "rsi14": round(rsi, 1),
            "ret_20d": round(ret20, 2) if ret20 is not None else None,
            "ret_60d": round(ret60, 2) if ret60 is not None else None,
            "avg_dd_1y": round(avg_dd, 2),
            "cur_dd_1y": round(cur_dd, 2),
        })
    return pd.DataFrame(rows)


def _solve_pin_offsets_2d(
    items: list[dict[str, Any]],
    x_min: float,
    x_max: float,
    y_min: float,
    y_max: float,
    plot_w: float = 560.0,
    plot_h: float = 330.0,
    obstacles: list[dict[str, Any]] | None = None,
    zone_box_norm: tuple[float, float, float, float] | None = None,
    zone_pill_norm: tuple[float, float, float, float] | None = None,
) -> list[tuple[float, float]]:
    """정규화 2D 공간에서 모든 산점도 점(특히 브론즈 헤일로·히어로 점)·구역 배지·다른 핀 충돌을 해소합니다."""
    if not items:
        return []
    xr = max(1e-6, x_max - x_min)
    yr = max(1e-6, y_max - y_min)

    obs_norm: list[dict[str, float]] = []
    if obstacles:
        for ob in obstacles:
            ox = (float(ob["x"]) - x_min) / xr
            oy = (float(ob["y"]) - y_min) / yr
            kind = str(ob.get("kind") or "bg")
            if kind == "hero":
                rx, ry, wt = 0.036, 0.052, 3.2
            elif kind == "zone":
                rx, ry, wt = 0.032, 0.046, 2.6
            else:
                rx, ry, wt = 0.022, 0.034, 1.8
            obs_norm.append({"x": ox, "y": oy, "rx": rx, "ry": ry, "wt": wt})

    # Dense cluster centroid for gentle outward nudge into open whitespace
    if obs_norm:
        clus_cx = sum(o["x"] for o in obs_norm) / len(obs_norm)
        clus_cy = sum(o["y"] for o in obs_norm) / len(obs_norm)
    else:
        clus_cx, clus_cy = 0.5, 0.5

    if zone_box_norm is not None:
        z_cx = (zone_box_norm[0] + zone_box_norm[2]) * 0.5
        z_cy = (zone_box_norm[1] + zone_box_norm[3]) * 0.5
    else:
        z_cx, z_cy = None, None

    def _box_hits_obs(cx: float, cy: float, bw: float, bh: float, pad: float = 0.008) -> float:
        pen = 0.0
        hw, hh = bw * 0.5 + pad, bh * 0.5 + pad
        for o in obs_norm:
            if abs(cx - o["x"]) < (hw + o["rx"]) and abs(cy - o["y"]) < (hh + o["ry"]):
                ov_x = (hw + o["rx"]) - abs(cx - o["x"])
                ov_y = (hh + o["ry"]) - abs(cy - o["y"])
                pen += o["wt"] * ov_x * ov_y * 120.0
        if zone_pill_norm is not None:
            px0, py0, px1, py1 = zone_pill_norm
            if not (cx + hw < px0 or cx - hw > px1 or cy + hh < py0 or cy - hh > py1):
                pen += 40.0
        return pen

    def _box_hits_other(cx: float, cy: float, bw: float, bh: float, placed: list[dict[str, float]], pad: float = 0.016) -> float:
        pen = 0.0
        for pl in placed:
            need_x = (bw + pl["bw"]) * 0.5 + pad
            need_y = (bh + pl["bh"]) * 0.5 + pad
            if abs(cx - pl["cx"]) < need_x and abs(cy - pl["cy"]) < need_y:
                pen += 30.0 * (need_x - abs(cx - pl["cx"])) * (need_y - abs(cy - pl["cy"])) * 100.0
        return pen

    def _candidate_score(cx: float, cy: float, ax0: float, ay0: float, bw: float, bh: float, placed: list[dict[str, float]]) -> float:
        score = _box_hits_obs(cx, cy, bw, bh) + _box_hits_other(cx, cy, bw, bh, placed)
        # Prefer staying close to anchor dot, while nudging cleanly outside zone box
        dist2 = (cx - ax0) ** 2 + (cy - ay0) ** 2
        score += dist2 * 14.0
        if zone_box_norm is not None:
            zx0, zy0, zx1, zy1 = zone_box_norm
            if zx0 <= cx <= zx1 and zy0 <= cy <= zy1:
                score += 1.6  # gentle preference to glide outside shaded zone box
        # Slight penalty for clipping plot borders
        if cx - bw * 0.5 < 0.02 or cx + bw * 0.5 > 0.98 or cy - bh * 0.5 < 0.05 or cy + bh * 0.5 > 0.93:
            score += 25.0
        return score

    # Slimmer hero pin box dimensions (~15-20% tighter footprint)
    nodes: list[dict[str, float]] = []
    angles = [0.0, 0.52, 1.05, 1.57, 2.09, 2.62, 3.14, 3.67, 4.19, 4.71, 5.24, 5.76]
    radii = [0.13, 0.19, 0.26, 0.34, 0.43]
    for it in items:
        nx = (float(it["x"]) - x_min) / xr
        ny = (float(it["y"]) - y_min) / yr
        plain = str(it.get("plain_text") or "")
        bw = min(0.23, max(0.105, 0.0110 * len(plain) + 0.032))
        bh = 0.076

        # Pick best initial open-whitespace position away from dots, zone pill, and other pins
        best_cx, best_cy = nx, ny
        best_sc = float("inf")
        for r_val in radii:
            for ang in angles:
                cx_t = min(0.98 - bw * 0.5, max(0.02 + bw * 0.5, nx + r_val * float(np.cos(ang))))
                cy_t = min(0.93 - bh * 0.5, max(0.05 + bh * 0.5, ny + r_val * float(np.sin(ang)) * 0.90))
                sc = _candidate_score(cx_t, cy_t, nx, ny, bw, bh, nodes)
                if sc < best_sc:
                    best_sc = sc
                    best_cx, best_cy = cx_t, cy_t
                if best_sc < 0.05:
                    break
            if best_sc < 0.05:
                break

        nodes.append({"ax0": nx, "ay0": ny, "cx": best_cx, "cy": best_cy, "bw": bw, "bh": bh})

    # Iterative repulsion: pin-to-pin, pin-to-ALL-dots, pin-to-zone-pill + gentle outward nudge
    pad_x, pad_y = 0.016, 0.016
    for _ in range(90):
        # 1) Pin-to-pin repulsion
        for i in range(len(nodes)):
            for j in range(i + 1, len(nodes)):
                a, b = nodes[i], nodes[j]
                dx = b["cx"] - a["cx"]
                dy = b["cy"] - a["cy"]
                need_x = (a["bw"] + b["bw"]) * 0.5 + pad_x
                need_y = (a["bh"] + b["bh"]) * 0.5 + pad_y
                if abs(dx) < need_x and abs(dy) < need_y:
                    ov_x = need_x - abs(dx)
                    ov_y = need_y - abs(dy)
                    sx = 1.0 if dx >= 0 else -1.0
                    sy = 1.0 if dy >= 0 else -1.0
                    if ov_y <= ov_x * 1.15:
                        push = ov_y * 0.58
                        a["cy"] -= sy * push
                        b["cy"] += sy * push
                    else:
                        push = ov_x * 0.58
                        a["cx"] -= sx * push
                        b["cx"] += sx * push

        # 2) Pin-to-all-dot obstacle repulsion (extra strong for hero & bronze-halo zone dots)
        for nd in nodes:
            hw, hh = nd["bw"] * 0.5 + 0.008, nd["bh"] * 0.5 + 0.008
            for o in obs_norm:
                dx = nd["cx"] - o["x"]
                dy = nd["cy"] - o["y"]
                need_x = hw + o["rx"]
                need_y = hh + o["ry"]
                if abs(dx) < need_x and abs(dy) < need_y:
                    ov_x = need_x - abs(dx)
                    ov_y = need_y - abs(dy)
                    sx = 1.0 if dx >= 0 else -1.0
                    sy = 1.0 if dy >= 0 else -1.0
                    gain = min(0.85, 0.28 * o["wt"])
                    if ov_y <= ov_x * 1.15:
                        nd["cy"] += sy * ov_y * gain
                    else:
                        nd["cx"] += sx * ov_x * gain

            # 3) Keep clear of outside zone badge pill
            if zone_pill_norm is not None:
                px0, py0, px1, py1 = zone_pill_norm
                pcx, pcy = (px0 + px1) * 0.5, (py0 + py1) * 0.5
                pw, ph = (px1 - px0) * 0.5, (py1 - py0) * 0.5
                dx = nd["cx"] - pcx
                dy = nd["cy"] - pcy
                need_x = hw + pw + 0.014
                need_y = hh + ph + 0.014
                if abs(dx) < need_x and abs(dy) < need_y:
                    ov_y = need_y - abs(dy)
                    sy = -1.0 if dy <= 0 else 1.0
                    nd["cy"] += sy * ov_y * 0.65

            # 4) Mild outward nudge away from dense cluster / shaded zone center + soft tether
            if z_cx is not None and z_cy is not None:
                zx0, zy0, zx1, zy1 = zone_box_norm  # type: ignore[misc]
                if zx0 <= nd["cx"] <= zx1 and zy0 <= nd["cy"] <= zy1:
                    vx = nd["cx"] - z_cx
                    vy = nd["cy"] - z_cy
                    vn = max(1e-4, float(np.hypot(vx, vy)))
                    nd["cx"] += (vx / vn) * 0.008
                    nd["cy"] += (vy / vn) * 0.008
            cvx = nd["cx"] - clus_cx
            cvy = nd["cy"] - clus_cy
            cvn = max(1e-4, float(np.hypot(cvx, cvy)))
            nd["cx"] += (cvx / cvn) * 0.0025
            nd["cy"] += (cvy / cvn) * 0.0025

            nd["cx"] += (nd["ax0"] - nd["cx"]) * 0.016
            nd["cy"] += (nd["ay0"] - nd["cy"]) * 0.016
            nd["cx"] = min(0.98 - nd["bw"] * 0.5, max(0.02 + nd["bw"] * 0.5, nd["cx"]))
            nd["cy"] = min(0.93 - nd["bh"] * 0.5, max(0.05 + nd["bh"] * 0.5, nd["cy"]))

    # Final strict polish pass: if any pin still overlaps any obstacle dot or pin, snap to nearest clean ring point
    for idx, nd in enumerate(nodes):
        others = [nodes[k] for k in range(len(nodes)) if k != idx]
        cur_pen = _box_hits_obs(nd["cx"], nd["cy"], nd["bw"], nd["bh"], pad=0.004) + _box_hits_other(nd["cx"], nd["cy"], nd["bw"], nd["bh"], others, pad=0.010)
        if cur_pen > 0.0:
            best_cx, best_cy, best_sc = nd["cx"], nd["cy"], cur_pen + ((nd["cx"] - nd["ax0"]) ** 2 + (nd["cy"] - nd["ay0"]) ** 2) * 8.0
            for r_val in [0.12, 0.17, 0.22, 0.28, 0.35, 0.42, 0.50]:
                for k_ang in range(24):
                    ang = (2.0 * np.pi * k_ang) / 24.0
                    cx_t = min(0.98 - nd["bw"] * 0.5, max(0.02 + nd["bw"] * 0.5, nd["ax0"] + r_val * float(np.cos(ang))))
                    cy_t = min(0.93 - nd["bh"] * 0.5, max(0.05 + nd["bh"] * 0.5, nd["ay0"] + r_val * float(np.sin(ang)) * 0.92))
                    sc = _box_hits_obs(cx_t, cy_t, nd["bw"], nd["bh"], pad=0.004) + _box_hits_other(cx_t, cy_t, nd["bw"], nd["bh"], others, pad=0.010)
                    sc += ((cx_t - nd["ax0"]) ** 2 + (cy_t - nd["ay0"]) ** 2) * 8.0
                    if sc < best_sc:
                        best_sc = sc
                        best_cx, best_cy = cx_t, cy_t
            nd["cx"], nd["cy"] = best_cx, best_cy

    out: list[tuple[float, float]] = []
    for nd in nodes:
        ax_px = (nd["cx"] - nd["ax0"]) * plot_w
        ay_px = -(nd["cy"] - nd["ay0"]) * plot_h
        out.append((round(ax_px, 1), round(ay_px, 1)))
    return out

def build_depth_pin_scatter_v5(
    df: pd.DataFrame,
    x_col: str,
    y_col: str,
    x_title: str,
    y_title: str,
    title: str,
    eval_map: dict[str, dict[str, Any]],
    mode: str,
    dd_thr: float | None = None,
    color_mode: str = "판정별",
    label_mode: str = "주요만",
    zone_rect: tuple[float, float, float, float, str] | None = None,
    zone_label_pos: str = "top-left",
    diag_lower_zone: tuple[float, float, str] | None = None,
    y_is_pct: bool = True,
) -> tuple[go.Figure, list[str]]:
    """v5.0.2 3계층 2.5D 산점도: 구역 밖 배지 라벨 · 매수 검토 녹색 핀 · 기타 구역 내 종목 브론즈 헤일로."""
    fig = go.Figure()
    if df is None or df.empty or x_col not in df.columns or y_col not in df.columns:
        fig.update_layout(height=420, plot_bgcolor="#FFFDF9", paper_bgcolor="#FFFDF9")
        return fig, []

    work = df.copy()
    work["symbol"] = work["symbol"].astype(str).str.strip().str.upper()
    work["_x"] = pd.to_numeric(work[x_col], errors="coerce")
    work["_y"] = pd.to_numeric(work[y_col], errors="coerce")
    work = work[work["_x"].notna() & work["_y"].notna() & np.isfinite(work["_x"]) & np.isfinite(work["_y"])].copy()
    if work.empty:
        fig.update_layout(height=420, plot_bgcolor="#FFFDF9", paper_bgcolor="#FFFDF9")
        return fig, []

    x_min_d, x_max_d = float(work["_x"].min()), float(work["_x"].max())
    y_min_d, y_max_d = float(work["_y"].min()), float(work["_y"].max())
    x_pad = max(1.5, (x_max_d - x_min_d) * 0.11)
    y_pad = max(1.5, (y_max_d - y_min_d) * 0.13)
    xr0, xr1 = x_min_d - x_pad, x_max_d + x_pad
    yr0, yr1 = y_min_d - y_pad, y_max_d + y_pad

    shapes: list[dict[str, Any]] = []
    annotations: list[dict[str, Any]] = []

    # Compute exact membership in the active highlight zone
    if diag_lower_zone is not None:
        d_min, d_max, d_lbl = diag_lower_zone
        d_span = max(1.0, d_max - d_min)
        xr0 = min(xr0, d_min - d_span * 0.06)
        xr1 = max(xr1, d_max + d_span * 0.06)
        yr0 = min(yr0, d_min - d_span * 0.13)
        yr1 = max(yr1, d_max + d_span * 0.08)
        tri_path = f"M {d_min:.2f},{d_min:.2f} L {d_max:.2f},{d_max:.2f} L {d_max:.2f},{d_min:.2f} Z"
        shapes.append({
            "type": "path", "xref": "x", "yref": "y", "path": tri_path,
            "fillcolor": "rgba(44, 110, 73, 0.08)",
            "line": {"color": "rgba(44, 110, 73, 0.35)", "width": 1.0, "dash": "dot"},
            "layer": "below",
        })
        shapes.append({
            "type": "line", "xref": "x", "yref": "y",
            "x0": d_min, "x1": d_max, "y0": d_min, "y1": d_max,
            "line": {"color": "#8A633C", "width": 1.5, "dash": "dash"},
            "layer": "below",
        })
        annotations.append({
            "x": d_min + d_span * 0.06, "y": d_min + d_span * 0.09,
            "xref": "x", "yref": "y",
            "text": "평소와 동일선 (y = x)",
            "showarrow": False, "xanchor": "left", "yanchor": "bottom",
            "font": {"size": 9.8, "color": "#8A633C"},
        })
        # Place zone pill CLEANLY OUTSIDE the shaded triangle (below bottom edge)
        annotations.append({
            "x": d_max, "y": d_min,
            "xref": "x", "yref": "y",
            "text": f"<b>{html.escape(d_lbl)}</b>",
            "showarrow": False, "xanchor": "right", "yanchor": "top",
            "yshift": -4,
            "bgcolor": "#2C6E49", "bordercolor": "#2C6E49", "borderwidth": 1, "borderpad": 3,
            "font": {"size": 10.0, "color": "#FFFDF9"},
        })
        work["_in_zone"] = work["_y"] < work["_x"]

    elif zone_rect is not None:
        x0, x1, y0, y1, z_lbl = zone_rect
        xr0 = min(xr0, x0 - max(1.0, (x1 - x0) * 0.08))
        xr1 = max(xr1, x1 + max(1.0, (x1 - x0) * 0.06))
        yr0 = min(yr0, y0 - max(1.0, (y1 - y0) * 0.08))
        yr1 = max(yr1, y1 + max(2.5, (y_max_d - y_min_d) * 0.17))
        shapes.append({
            "type": "rect", "xref": "x", "yref": "y",
            "x0": x0, "x1": x1, "y0": y0, "y1": y1,
            "fillcolor": "rgba(44, 110, 73, 0.08)",
            "line": {"color": "rgba(44, 110, 73, 0.40)", "width": 1.1, "dash": "dash"},
            "layer": "below",
        })
        # Place zone label pill CLEANLY OUTSIDE the shaded box (above its top border)
        zx_mid = (x0 + x1) * 0.5
        annotations.append({
            "x": zx_mid, "y": y1,
            "xref": "x", "yref": "y",
            "text": f"<b>{html.escape(z_lbl)}</b>",
            "showarrow": False, "xanchor": "center", "yanchor": "bottom",
            "yshift": 5,
            "bgcolor": "#2C6E49", "bordercolor": "#2C6E49", "borderwidth": 1, "borderpad": 3,
            "font": {"size": 10.0, "color": "#FFFDF9"},
        })
        work["_in_zone"] = (work["_x"] >= x0) & (work["_x"] <= x1) & (work["_y"] >= y0) & (work["_y"] <= y1)
    else:
        work["_in_zone"] = False

    if dd_thr is not None and diag_lower_zone is None:
        yr1 = max(yr1, dd_thr + max(2.0, (y_max_d - y_min_d) * 0.10))
        shapes.append({
            "type": "line", "xref": "x", "yref": "y",
            "x0": xr0, "x1": xr1, "y0": dd_thr, "y1": dd_thr,
            "line": {"color": "#A67C52", "width": 1.5, "dash": "dash"},
            "layer": "below",
        })
        annotations.append({
            "x": xr1 - (xr1 - xr0) * 0.02, "y": dd_thr, "xref": "x", "yref": "y",
            "text": f"{mode} 기준선 ({_fmt_dd_thresh(dd_thr)})",
            "showarrow": False, "xanchor": "right", "yanchor": "bottom",
            "yshift": 3, "font": {"size": 10.0, "color": "#8A633C"},
        })

    sec_palette_list = [
        "#2C6E49", "#1F6F78", "#1D3557", "#A67C52",
        "#9E3E2E", "#6D597A", "#6A7F4F", "#52524E", "#457B9D",
    ]
    sec_palette = {
        sec: sec_palette_list[i % len(sec_palette_list)]
        for i, sec in enumerate(SECTOR_ORDER)
    }

    work["_code"] = work["symbol"].map(lambda s: str((eval_map.get(s) or {}).get("decision") or "SKIP").upper())
    work["_sector"] = work["symbol"].map(sector_of)
    hero_df = work[work["_code"] == "PLAN_BUY"].copy()
    bg_df = work[work["_code"] != "PLAN_BUY"].copy()
    bg_zone_df = bg_df[bg_df["_in_zone"]].copy()
    bg_out_df = bg_df[~bg_df["_in_zone"]].copy()

    # Layer 2a: Bronze outer ring halo for non-매수 검토 stocks inside the active highlight zone
    if not bg_zone_df.empty:
        fig.add_trace(go.Scatter(
            x=bg_zone_df["_x"], y=bg_zone_df["_y"], mode="markers",
            name="구역 내 후보 (기타)",
            showlegend=(color_mode != "섹터별"),
            marker={
                "size": 17,
                "color": "rgba(166, 124, 82, 0.14)",
                "line": {"color": "#A67C52", "width": 1.6},
            },
            hoverinfo="skip",
        ))

    # Layer 2b & 3 markers + dynamic legend
    if color_mode == "섹터별":
        present_secs = [s for s in SECTOR_ORDER if s in set(work["_sector"].tolist())]
        extra_secs = [s for s in sorted(set(work["_sector"].tolist())) if s not in present_secs]
        ordered_secs = present_secs + extra_secs
        for sec in ordered_secs:
            scol = sec_palette.get(sec, "#7A746B")
            sub_bg = bg_df[bg_df["_sector"] == sec]
            sub_hr = hero_df[hero_df["_sector"] == sec]
            if not sub_bg.empty:
                bg_hover = [
                    f"<b>{ko_name(s)}</b> ({s})<br>섹터: {sec}<br>판정: {_verdict_badge_style(c)[0]}<br>{x_title}: {xv:.1f}<br>{y_title}: {yv:.1f}%"
                    if y_is_pct else
                    f"<b>{ko_name(s)}</b> ({s})<br>섹터: {sec}<br>판정: {_verdict_badge_style(c)[0]}<br>{x_title}: {xv:.1f}<br>{y_title}: {yv:.1f}"
                    for s, c, xv, yv in zip(sub_bg["symbol"], sub_bg["_code"], sub_bg["_x"], sub_bg["_y"])
                ]
                fig.add_trace(go.Scatter(
                    x=sub_bg["_x"], y=sub_bg["_y"], mode="markers",
                    name=sec, legendgroup=sec,
                    marker={"size": 9.2, "color": scol, "opacity": 0.80, "line": {"color": "#FFFDF9", "width": 1.0}},
                    hovertext=bg_hover, hoverinfo="text",
                ))
            else:
                fig.add_trace(go.Scatter(
                    x=[None], y=[None], mode="markers",
                    name=sec, legendgroup=sec,
                    marker={"size": 9.2, "color": scol, "opacity": 0.85},
                    hoverinfo="skip",
                ))
            if not sub_hr.empty:
                hr_hover = [
                    f"<b>{ko_name(s)}</b> ({s})<br>섹터: {sec}<br>판정: 매수 검토<br>{x_title}: {xv:.1f}<br>{y_title}: {yv:.1f}%"
                    if y_is_pct else
                    f"<b>{ko_name(s)}</b> ({s})<br>섹터: {sec}<br>판정: 매수 검토<br>{x_title}: {xv:.1f}<br>{y_title}: {yv:.1f}"
                    for s, xv, yv in zip(sub_hr["symbol"], sub_hr["_x"], sub_hr["_y"])
                ]
                fig.add_trace(go.Scatter(
                    x=sub_hr["_x"], y=sub_hr["_y"], mode="markers",
                    name=sec, legendgroup=sec, showlegend=False,
                    marker={"size": 12.5, "color": scol, "opacity": 1.0, "line": {"color": "#2C6E49", "width": 2.4}},
                    hovertext=hr_hover, hoverinfo="text",
                ))
    else:
        if not bg_out_df.empty:
            out_hover = [
                f"<b>{ko_name(s)}</b> ({s})<br>판정: {_verdict_badge_style(c)[0]}<br>{x_title}: {xv:.1f}<br>{y_title}: {yv:.1f}%"
                if y_is_pct else
                f"<b>{ko_name(s)}</b> ({s})<br>판정: {_verdict_badge_style(c)[0]}<br>{x_title}: {xv:.1f}<br>{y_title}: {yv:.1f}"
                for s, c, xv, yv in zip(bg_out_df["symbol"], bg_out_df["_code"], bg_out_df["_x"], bg_out_df["_y"])
            ]
            fig.add_trace(go.Scatter(
                x=bg_out_df["_x"], y=bg_out_df["_y"], mode="markers",
                name="비교군",
                marker={"size": 8.5, "color": "#A8A095", "opacity": 0.65, "line": {"color": "#FFFDF9", "width": 1.0}},
                hovertext=out_hover, hoverinfo="text",
            ))
        if not bg_zone_df.empty:
            z_hover = [
                f"<b>{ko_name(s)}</b> ({s})<br>구역 내 후보 · 판정: {_verdict_badge_style(c)[0]}<br>{x_title}: {xv:.1f}<br>{y_title}: {yv:.1f}%"
                if y_is_pct else
                f"<b>{ko_name(s)}</b> ({s})<br>구역 내 후보 · 판정: {_verdict_badge_style(c)[0]}<br>{x_title}: {xv:.1f}<br>{y_title}: {yv:.1f}"
                for s, c, xv, yv in zip(bg_zone_df["symbol"], bg_zone_df["_code"], bg_zone_df["_x"], bg_zone_df["_y"])
            ]
            fig.add_trace(go.Scatter(
                x=bg_zone_df["_x"], y=bg_zone_df["_y"], mode="markers",
                name="구역 내 후보 (dot)", showlegend=False,
                marker={"size": 8.5, "color": "#A67C52", "opacity": 0.92, "line": {"color": "#FFFDF9", "width": 1.0}},
                hovertext=z_hover, hoverinfo="text",
            ))
        if not hero_df.empty:
            hero_hover = [
                f"<b>{ko_name(s)}</b> ({s})<br>판정: 매수 검토<br>{x_title}: {xv:.1f}<br>{y_title}: {yv:.1f}%"
                if y_is_pct else
                f"<b>{ko_name(s)}</b> ({s})<br>판정: 매수 검토<br>{x_title}: {xv:.1f}<br>{y_title}: {yv:.1f}"
                for s, xv, yv in zip(hero_df["symbol"], hero_df["_x"], hero_df["_y"])
            ]
            fig.add_trace(go.Scatter(
                x=hero_df["_x"], y=hero_df["_y"], mode="markers",
                name="매수 검토",
                marker={"size": 12.0, "color": "#2C6E49", "line": {"color": "#FFFDF9", "width": 1.8}},
                hovertext=hero_hover, hoverinfo="text",
            ))

    # Layer 3: Front hero pin callouts ONLY for active-strategy 매수 검토 stocks (all-dot repulsion + translucent slimmer pills)
    hero_syms: list[str] = []
    hero_norm_boxes: list[tuple[float, float, float, float]] = []
    if not hero_df.empty:
        hero_df = hero_df.sort_values("_y", ascending=True)
        pin_items: list[dict[str, Any]] = []
        for _, r in hero_df.iterrows():
            s = r["symbol"]
            sec = r["_sector"]
            yv = float(r["_y"])
            val_txt = f"{yv:+.1f}%" if (y_is_pct and yv > 0 and y_col == "ret_60d") else (f"{yv:.1f}%" if y_is_pct else f"{yv:.1f}")
            plain = f"● {ko_name(s)} {val_txt}"
            pin_items.append({
                "symbol": s, "sector": sec, "x": float(r["_x"]), "y": yv,
                "val_txt": val_txt, "plain_text": plain,
            })

        xr_span = max(1e-6, xr1 - xr0)
        yr_span = max(1e-6, yr1 - yr0)
        all_obstacles: list[dict[str, Any]] = []
        for _, r in bg_out_df.iterrows():
            all_obstacles.append({"x": float(r["_x"]), "y": float(r["_y"]), "kind": "bg"})
        for _, r in bg_zone_df.iterrows():
            all_obstacles.append({"x": float(r["_x"]), "y": float(r["_y"]), "kind": "zone"})
        for _, r in hero_df.iterrows():
            all_obstacles.append({"x": float(r["_x"]), "y": float(r["_y"]), "kind": "hero"})

        zone_box_norm: tuple[float, float, float, float] | None = None
        zone_pill_norm: tuple[float, float, float, float] | None = None
        if diag_lower_zone is not None:
            d_min_z, d_max_z, d_lbl_z = diag_lower_zone
            zone_box_norm = ((d_min_z - xr0) / xr_span, (d_min_z - yr0) / yr_span, (d_max_z - xr0) / xr_span, (d_max_z - yr0) / yr_span)
            px_r = (d_max_z - xr0) / xr_span
            pw_n = min(0.42, max(0.18, 0.014 * len(d_lbl_z) + 0.04))
            py_t = (d_min_z - yr0) / yr_span
            zone_pill_norm = (px_r - pw_n, py_t - 0.09, px_r + 0.01, py_t + 0.01)
        elif zone_rect is not None:
            zx0_r, zx1_r, zy0_r, zy1_r, z_lbl_z = zone_rect
            zone_box_norm = ((zx0_r - xr0) / xr_span, (zy0_r - yr0) / yr_span, (zx1_r - xr0) / xr_span, (zy1_r - yr0) / yr_span)
            px_m = (((zx0_r + zx1_r) * 0.5) - xr0) / xr_span
            pw_n = min(0.40, max(0.16, 0.013 * len(z_lbl_z) + 0.04))
            py_b = (zy1_r - yr0) / yr_span
            zone_pill_norm = (px_m - pw_n * 0.5, py_b, px_m + pw_n * 0.5, py_b + 0.09)

        offsets = _solve_pin_offsets_2d(
            pin_items, xr0, xr1, yr0, yr1,
            plot_w=560.0, plot_h=330.0,
            obstacles=all_obstacles,
            zone_box_norm=zone_box_norm,
            zone_pill_norm=zone_pill_norm,
        )
        for it, (ax_px, ay_px) in zip(pin_items, offsets):
            s = it["symbol"]
            hero_syms.append(s)
            dot_col = sec_palette.get(it["sector"], "#2C6E49") if color_mode == "섹터별" else "#2C6E49"
            annotations.append({
                "x": it["x"], "y": it["y"], "xref": "x", "yref": "y",
                "text": f'<span style="color:{dot_col};">●</span> <b>{ko_name(s)}</b> {it["val_txt"]}',
                "showarrow": True, "arrowhead": 0, "arrowwidth": 1.0,
                "arrowcolor": "rgba(44, 110, 73, 0.55)", "standoff": 4,
                "ax": ax_px, "ay": ay_px,
                "bgcolor": "rgba(255, 253, 249, 0.86)",
                "bordercolor": "#2C6E49", "borderwidth": 1.1, "borderpad": 2.5,
                "font": {"size": 9.5, "color": "#1F2421"},
            })
            cx_n = (it["x"] - xr0) / xr_span + ax_px / 560.0
            cy_n = (it["y"] - yr0) / yr_span - ay_px / 330.0
            bw = min(0.23, max(0.105, 0.0110 * len(it["plain_text"]) + 0.032))
            hero_norm_boxes.append((cx_n - bw * 0.5, cy_n - 0.040, cx_n + bw * 0.5, cy_n + 0.040))

    # Secondary labels in 전체 mode: muted 9.5px alternating labels
    if label_mode == "전체" and not bg_df.empty:
        xr_span = max(1e-6, xr1 - xr0)
        yr_span = max(1e-6, yr1 - yr0)
        placed_boxes: list[tuple[float, float, float, float]] = list(hero_norm_boxes)
        pos_candidates = [
            ("top center", 0.0, 0.044),
            ("bottom center", 0.0, -0.044),
            ("middle right", 0.062, 0.0),
            ("middle left", -0.062, 0.0),
            ("top right", 0.050, 0.038),
            ("top left", -0.050, 0.038),
            ("bottom right", 0.050, -0.038),
            ("bottom left", -0.050, -0.038),
        ]
        by_pos: dict[str, tuple[list[float], list[float], list[str]]] = {}
        for _, r in bg_df.iterrows():
            nm = ko_name(r["symbol"])
            nx = (float(r["_x"]) - xr0) / xr_span
            ny = (float(r["_y"]) - yr0) / yr_span
            lw = min(0.16, max(0.06, 0.0115 * len(nm) + 0.02))
            lh = 0.044
            chosen = None
            for pos_name, dx, dy in pos_candidates:
                bx0 = nx + dx - lw * 0.5
                by0 = ny + dy - lh * 0.5
                bx1 = bx0 + lw
                by1 = by0 + lh
                if bx0 < -0.02 or bx1 > 1.02 or by0 < -0.02 or by1 > 1.02:
                    continue
                hit = any(not (bx1 < px0 or bx0 > px1 or by1 < py0 or by0 > py1) for px0, py0, px1, py1 in placed_boxes)
                if not hit:
                    chosen = (pos_name, (bx0, by0, bx1, by1))
                    break
            if chosen is not None:
                pname, box = chosen
                placed_boxes.append(box)
                bx, by, bt = by_pos.setdefault(pname, ([], [], []))
                bx.append(float(r["_x"]))
                by.append(float(r["_y"]))
                bt.append(nm)
        for pname, (xs_l, ys_l, ts_l) in by_pos.items():
            fig.add_trace(go.Scatter(
                x=xs_l, y=ys_l, mode="text",
                text=ts_l,
                textposition=pname,
                textfont={"size": 9.5, "color": "#6E675C"},
                showlegend=False, hoverinfo="skip",
            ))

    fig.update_layout(
        title={"text": title, "font": {"size": 14.5, "color": "#1F2421"}, "x": 0.02, "xanchor": "left"},
        shapes=shapes, annotations=annotations,
        plot_bgcolor="#FFFDF9", paper_bgcolor="#FFFDF9",
        height=435, margin={"l": 54, "r": 18, "t": 68 if color_mode == "섹터별" else 56, "b": 46},
        legend={
            "orientation": "h", "yanchor": "bottom", "y": 1.02,
            "xanchor": "right", "x": 1.0,
            "font": {"size": 9.8 if color_mode == "섹터별" else 10.5, "color": "#3C3730"},
        },
        xaxis={"title": x_title, "range": [xr0, xr1], "gridcolor": "#ECE6DA", "zeroline": False, "color": "#554F46", "tickfont": {"size": 10.5}},
        yaxis={"title": y_title, "range": [yr0, yr1], "gridcolor": "#ECE6DA", "zeroline": (y_min_d < 0 < y_max_d), "zerolinecolor": "#B5AEA2", "zerolinewidth": 1.0, "color": "#554F46", "ticksuffix": "%" if y_is_pct else "", "tickfont": {"size": 10.5}},
    )
    return fig, hero_syms


def _render_zone_side_panel(
    zone_items: list[dict[str, Any]],
    subtitle: str,
    choice_key: str,
    panel_height: int = 435,
) -> None:
    """우측 30% '이 구역 종목' 카드: 매수 검토 상단 분리 + 구분선 + 연구소 점프 버튼."""
    buy_items = [it for it in zone_items if it.get("is_buy")]
    other_items = [it for it in zone_items if not it.get("is_buy")]
    total_cnt = len(zone_items)

    with st.container(border=True, height=panel_height):
        st.markdown(
            f'<div style="padding:2px 2px 8px 2px;border-bottom:1px solid #EAE3D7;margin-bottom:8px;">'
            f'<div style="font-size:15px;font-weight:800;color:#1F2421;letter-spacing:-0.01em;">'
            f'이 구역 종목 · {total_cnt}개</div>'
            f'<div style="font-size:11.5px;color:#787166;margin-top:2px;">{html.escape(subtitle)}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )
        if total_cnt == 0:
            st.markdown(
                '<div style="padding:28px 8px;text-align:center;color:#787166;font-size:12.5px;line-height:1.5;">'
                '현재 활성 구역 조건에 해당하는<br>스윙 종목이 없습니다.</div>',
                unsafe_allow_html=True,
            )
            return

        def _draw_row(it: dict[str, Any], idx_key: str) -> None:
            sym = str(it["symbol"]).upper()
            name_ko = ko_name(sym)
            metric_line = str(it.get("metric_line") or "")
            badge_html = (
                '<span style="display:inline-block;margin-left:5px;padding:1px 6px;border-radius:999px;'
                'font-size:10px;font-weight:700;color:#23533A;background:#E6F1EA;vertical-align:middle;">매수 검토</span>'
                if it.get("is_buy") else ""
            )
            rc1, rc2 = st.columns([2.35, 1.05], gap="small", vertical_alignment="center")
            with rc1:
                st.markdown(
                    f'<div title="{html.escape(sym)}" style="padding:3px 0;line-height:1.3;">'
                    f'<div style="font-size:13px;font-weight:700;color:#1F2421;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">'
                    f'{html.escape(name_ko)}{badge_html}</div>'
                    f'<div style="font-size:11px;color:#787166;margin-top:1px;">{html.escape(metric_line)}</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            with rc2:
                st.button(
                    "연구소",
                    key=f"v502_zone_lab_{choice_key}_{idx_key}_{sym}",
                    on_click=_cb_jump_to_lab,
                    args=(sym,),
                    use_container_width=True,
                )

        for i, it in enumerate(buy_items):
            _draw_row(it, f"b{i}")

        if buy_items and other_items:
            st.markdown(
                '<div style="display:flex;align-items:center;gap:8px;margin:8px 0 6px 0;">'
                '<div style="flex:1;height:1px;background:#E6DFD3;"></div>'
                '<div style="font-size:10.5px;font-weight:600;color:#8A8174;white-space:nowrap;">기타 구역 종목</div>'
                '<div style="flex:1;height:1px;background:#E6DFD3;"></div>'
                '</div>',
                unsafe_allow_html=True,
            )

        for i, it in enumerate(other_items):
            _draw_row(it, f"o{i}")


def _corr_tier_style(val: float) -> tuple[str, str, str, str]:
    """상관계수 구간별 (라벨, 막대/글자색, 배지 배경색, 배지 글자색)을 반환합니다."""
    if val < 0.20:
        return "분산 우수", "#2C6E49", "#E6F1EA", "#23533A"
    if val < 0.40:
        return "안전", "#5B8C6E", "#EDF4EF", "#2D5A40"
    if val < 0.70:
        return "보통", "#A67C52", "#F7EFE5", "#7C5A37"
    return "겹침 주의", "#9E3E2E", "#F8ECE9", "#8A3326"


def _compute_correlation_analysis_v5(
    ohlcv_df: pd.DataFrame,
    syms: list[str],
) -> tuple[pd.DataFrame, list[str], list[tuple[str, str, float]]]:
    """65거래일 수익률 상관계수 행렬과 순수 상삼각(i < j) 고유 쌍 목록을 반환합니다."""
    dedup_syms: list[str] = []
    seen: set[str] = set()
    for s in syms:
        u = str(s).strip().upper()
        if u and u not in seen:
            seen.add(u)
            dedup_syms.append(u)
    if ohlcv_df is None or ohlcv_df.empty or len(dedup_syms) < 2:
        return pd.DataFrame(), [], []
    sub = ohlcv_df[ohlcv_df["symbol"].astype(str).str.strip().str.upper().isin(seen)].copy()
    if sub.empty:
        return pd.DataFrame(), [], []
    sub["symbol"] = sub["symbol"].astype(str).str.strip().str.upper()
    piv = sub.pivot_table(index="date", columns="symbol", values="close", aggfunc="last").sort_index().tail(65)
    rets = piv.pct_change().dropna(how="all")
    cols = [s for s in dedup_syms if s in rets.columns and rets[s].dropna().shape[0] >= 5]
    if len(cols) < 2:
        return pd.DataFrame(), [], []
    corr = rets[cols].corr()
    unique_pairs: list[tuple[str, str, float]] = []
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            v = corr.iloc[i, j]
            if pd.notna(v) and np.isfinite(float(v)):
                unique_pairs.append((cols[i], cols[j], float(v)))
    return corr, cols, unique_pairs


def _build_buy_combo_card_html(
    buy_syms: list[str],
    buy_pairs: list[tuple[str, str, float]],
    mode: str,
) -> str:
    """Card A: 오늘 매수 검토 조합 겹침 (최대 6쌍 가로 막대 게이지 0.00 ~ 1.00)."""
    pairs_sorted = sorted(buy_pairs, key=lambda x: x[2], reverse=True)
    shown = pairs_sorted[:6]
    total_buy = len(buy_syms)
    total_pairs = len(buy_pairs)

    if total_buy < 2 or not shown:
        return (
            '<div style="background:#FFFDF9;border:1px solid #E6DFD3;border-radius:14px;padding:18px 20px;margin-bottom:14px;">'
            f'<div style="font-size:15px;font-weight:800;color:#1F2421;">오늘 매수 검토 조합 겹침 ({total_buy}종목)</div>'
            f'<div style="font-size:12px;color:#787166;margin-top:4px;">{html.escape(mode)} 매수 검토 종목이 2개 이상일 때 조합 내 동행 위험을 비교합니다.</div>'
            '</div>'
        )

    rows_html: list[str] = []
    for a, b, val in shown:
        tier_lbl, bar_col, pill_bg, pill_fg = _corr_tier_style(val)
        pct = max(2.0, min(100.0, max(0.0, val) * 100.0))
        pair_txt = f"{html.escape(ko_name(a))} ↔ {html.escape(ko_name(b))}"
        val_txt = f"{val:.2f}"
        rows_html.append(
            '<div style="display:grid;grid-template-columns:165px 46px 1fr 74px;align-items:center;gap:10px;padding:7px 0;border-bottom:1px solid #F2EDE4;">'
            f'<div title="{html.escape(a)} ↔ {html.escape(b)}" style="font-size:12.5px;font-weight:600;color:#2A2825;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">{pair_txt}</div>'
            f'<div style="font-size:12.5px;font-weight:800;color:{bar_col};text-align:right;font-variant-numeric:tabular-nums;">{val_txt}</div>'
            '<div style="position:relative;height:12px;background:#F3EFE7;border-radius:999px;overflow:hidden;">'
            f'<div style="position:absolute;left:50%;top:0;bottom:0;width:1px;background:#DFD7C8;"></div>'
            f'<div style="height:100%;width:{pct:.1f}%;background:{bar_col};border-radius:999px;"></div>'
            '</div>'
            f'<div style="text-align:right;"><span style="display:inline-block;padding:2px 8px;border-radius:999px;font-size:10.5px;font-weight:700;color:{pill_fg};background:{pill_bg};border:1px solid {bar_col}33;white-space:nowrap;">{tier_lbl}</span></div>'
            '</div>'
        )

    sub_note = f"{html.escape(mode)} 매수 후보끼리 같이 움직이는지 확인합니다"
    if total_pairs > 6:
        sub_note += f" (전체 {total_pairs}쌍 중 상위 6쌍 표시)"

    return (
        '<div style="background:#FFFDF9;border:1px solid #E6DFD3;border-radius:14px;padding:16px 20px 12px 20px;margin-bottom:14px;">'
        '<div style="display:flex;align-items:baseline;justify-content:space-between;gap:12px;margin-bottom:2px;">'
        f'<div style="font-size:15px;font-weight:800;color:#1F2421;">오늘 매수 검토 조합 겹침 ({total_buy}종목 · {total_pairs}쌍)'
        '<span style="display:inline-block;margin-left:8px;padding:2px 8px;border-radius:999px;font-size:10.5px;font-weight:700;color:#7C5A37;background:#F5EDE2;vertical-align:middle;">조합 점검</span></div>'
        '</div>'
        f'<div style="font-size:11.5px;color:#787166;margin-bottom:10px;">{sub_note}</div>'
        '<div style="display:grid;grid-template-columns:165px 46px 1fr 74px;gap:10px;font-size:10.5px;color:#8A8174;margin-bottom:4px;">'
        '<div></div><div></div>'
        '<div style="display:flex;justify-content:space-between;"><span>0.00</span><span>0.50</span><span>1.00</span></div>'
        '<div></div>'
        '</div>'
        f'{"".join(rows_html)}'
        '</div>'
    )


def _build_top3_bento_card_html(
    title: str,
    pairs: list[tuple[str, str, float]],
    kind: str,
) -> str:
    """Card B: 50/50 Bento card for 겹침 주의 TOP 3 (red) or 분산 우수 TOP 3 (green, negative supported)."""
    is_risk = (kind == "risk")
    accent = "#9E3E2E" if is_risk else "#2C6E49"
    pill_lbl = "주의" if is_risk else "분산 우수"
    pill_bg = "#F8ECE9" if is_risk else "#E6F1EA"
    pill_fg = "#8A3326" if is_risk else "#23533A"

    if not pairs:
        empty_msg = "0.70 이상 겹침 주의 쌍이 없습니다. 현재 비교 대상은 모두 분산 기준 이내입니다." if is_risk else "비교 가능한 종목 쌍이 부족합니다."
        return (
            '<div style="background:#FFFDF9;border:1px solid #E6DFD3;border-radius:14px;padding:16px 18px;height:100%;">'
            f'<div style="display:flex;align-items:center;gap:8px;margin-bottom:10px;">'
            f'<span style="font-size:14px;font-weight:800;color:#1F2421;">{html.escape(title)}</span>'
            f'<span style="display:inline-block;width:28px;height:4px;border-radius:999px;background:{accent};"></span>'
            '</div>'
            f'<div style="font-size:12px;color:#6E675C;background:#F8F5EE;border:1px dashed #DFD7C8;border-radius:10px;padding:14px;text-align:center;">{html.escape(empty_msg)}</div>'
            '</div>'
        )

    rows_html: list[str] = []
    max_neg = max([abs(min(0.0, v)) for _, _, v in pairs] + [0.20])
    for a, b, val in pairs[:3]:
        pair_txt = f"{html.escape(ko_name(a))} ↔ {html.escape(ko_name(b))}"
        val_txt = f"{val:.2f}"
        if is_risk:
            w_pct = max(6.0, min(100.0, max(0.0, val) * 100.0))
            bar_html = (
                '<div style="position:relative;height:10px;background:#F3EFE7;border-radius:999px;overflow:hidden;">'
                f'<div style="height:100%;width:{w_pct:.1f}%;background:{accent};border-radius:999px;"></div>'
                '</div>'
            )
        else:
            # Support negative values cleanly around a centered 0.00 reference line
            if val < 0:
                neg_w = max(6.0, min(48.0, (abs(val) / max_neg) * 44.0))
                left_pos = 50.0 - neg_w
                bar_html = (
                    '<div style="position:relative;height:10px;background:#F3EFE7;border-radius:999px;overflow:hidden;">'
                    '<div style="position:absolute;left:50%;top:0;bottom:0;width:1px;background:#D6CFC0;"></div>'
                    f'<div style="position:absolute;left:{left_pos:.1f}%;width:{neg_w:.1f}%;top:0;bottom:0;background:{accent};border-radius:999px;"></div>'
                    '</div>'
                )
            else:
                pos_w = max(4.0, min(48.0, (val / max(0.50, val)) * 42.0))
                bar_html = (
                    '<div style="position:relative;height:10px;background:#F3EFE7;border-radius:999px;overflow:hidden;">'
                    '<div style="position:absolute;left:50%;top:0;bottom:0;width:1px;background:#D6CFC0;"></div>'
                    f'<div style="position:absolute;left:50%;width:{pos_w:.1f}%;top:0;bottom:0;background:{accent};border-radius:999px;"></div>'
                    '</div>'
                )
        rows_html.append(
            '<div style="display:grid;grid-template-columns:145px 44px 1fr 64px;align-items:center;gap:8px;padding:7px 0;border-bottom:1px solid #F2EDE4;">'
            f'<div title="{html.escape(a)} ↔ {html.escape(b)}" style="font-size:12px;font-weight:600;color:#2A2825;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">{pair_txt}</div>'
            f'<div style="font-size:12px;font-weight:800;color:{accent};text-align:right;font-variant-numeric:tabular-nums;">{val_txt}</div>'
            f'{bar_html}'
            f'<div style="text-align:right;"><span style="display:inline-block;padding:2px 7px;border-radius:999px;font-size:10px;font-weight:700;color:{pill_fg};background:{pill_bg};white-space:nowrap;">{pill_lbl}</span></div>'
            '</div>'
        )

    return (
        '<div style="background:#FFFDF9;border:1px solid #E6DFD3;border-radius:14px;padding:16px 18px;height:100%;">'
        f'<div style="display:flex;align-items:center;gap:8px;margin-bottom:8px;">'
        f'<span style="font-size:14px;font-weight:800;color:#1F2421;">{html.escape(title)}</span>'
        f'<span style="display:inline-block;width:28px;height:4px;border-radius:999px;background:{accent};"></span>'
        '</div>'
        f'{"".join(rows_html)}'
        '</div>'
    )


def build_tile_correlation_heatmap_v5(
    ohlcv_df: pd.DataFrame,
    syms: list[str],
    label: str,
    eval_map: dict[str, dict[str, Any]] | None = None,
    color_mode: str = "판정별",
    label_mode: str = "주요만",
) -> tuple[go.Figure, int]:
    """v5.0.2 하삼각 타일형 상관관계 히트맵 (i > j만 표시 · 대각 1.00 및 상삼각 제거)."""
    fig = go.Figure()
    corr, cols, unique_pairs = _compute_correlation_analysis_v5(ohlcv_df, syms)
    if corr.empty or len(cols) < 2:
        fig.update_layout(height=360, plot_bgcolor="#FFFDF9", paper_bgcolor="#FFFDF9")
        return fig, 0

    overlap_pairs = sum(1 for _, _, v in unique_pairs if v >= 0.70)
    ev = eval_map or {}

    # Order rows/cols by active toggle: 판정별 (매수 검토 first) vs 섹터별 (grouped by sector)
    if color_mode == "섹터별":
        sec_rank = {sec: idx for idx, sec in enumerate(SECTOR_ORDER)}
        cols_ord = sorted(cols, key=lambda s: (sec_rank.get(sector_of(s), 99), s))
    else:
        buy_first = [s for s in cols if str((ev.get(s) or {}).get("decision") or "").upper() == "PLAN_BUY"]
        others = [s for s in cols if s not in set(buy_first)]
        cols_ord = buy_first + others

    n = len(cols_ord)
    corr_ord = corr.loc[cols_ord, cols_ord]
    names = [ko_name(s) for s in cols_ord]
    z_raw = corr_ord.values

    # Strictly lower-triangle (i > j); diagonal & upper half set to None (blank)
    z_tri: list[list[float | None]] = []
    hover_tri: list[list[str]] = []
    annotations: list[dict[str, Any]] = []
    for i in range(n):
        row_z: list[float | None] = []
        row_h: list[str] = []
        for j in range(n):
            if i > j and pd.notna(z_raw[i, j]) and np.isfinite(float(z_raw[i, j])):
                v = float(z_raw[i, j])
                row_z.append(v)
                tier_lbl, _, _, _ = _corr_tier_style(v)
                row_h.append(f"<b>{names[i]} ↔ {names[j]}</b><br>상관계수: {v:.2f} ({tier_lbl})")
                # Text emphasis based on 주요만 | 전체 toggle
                if label_mode == "주요만":
                    if v >= 0.70:
                        t_col, t_txt, t_sz = "#7A2318", f"<b>{v:.2f}</b>", 10.5
                    elif v <= 0.15:
                        t_col, t_txt, t_sz = "#1E5134", f"<b>{v:.2f}</b>", 10.5
                    else:
                        t_col, t_txt, t_sz = "#9E9587", f"{v:.2f}", 9.2
                else:
                    t_col, t_txt, t_sz = "#1F2421", f"{v:.2f}", 9.8
                annotations.append({
                    "x": names[j], "y": names[i], "text": t_txt,
                    "showarrow": False, "xref": "x", "yref": "y",
                    "font": {"size": t_sz, "color": t_col},
                })
            else:
                row_z.append(None)
                row_h.append("")
        z_tri.append(row_z)
        hover_tri.append(row_h)

    fig.add_trace(go.Heatmap(
        z=z_tri, x=names, y=names,
        hovertext=hover_tri, hoverinfo="text",
        colorscale=[[0.0, "#CBE3D6"], [0.35, "#E8F2EC"], [0.60, "#F5EFE5"], [0.82, "#E8C7B8"], [1.0, "#C46D5E"]],
        zmin=-0.25, zmax=1.0, xgap=5, ygap=5, showscale=True,
        hoverongaps=False,
        colorbar={"title": "상관계수", "thickness": 11, "len": 0.85},
    ))

    # Group guide borders respecting 판정별 | 섹터별
    shapes: list[dict[str, Any]] = []
    if color_mode == "섹터별":
        start = 0
        while start < n:
            cur_sec = sector_of(cols_ord[start])
            end = start
            while end + 1 < n and sector_of(cols_ord[end + 1]) == cur_sec:
                end += 1
            if end < n - 1:
                shapes.append({
                    "type": "line", "xref": "x", "yref": "y",
                    "x0": -0.5, "x1": end + 0.5, "y0": end + 0.5, "y1": end + 0.5,
                    "line": {"color": "#A67C52", "width": 1.2, "dash": "dash"},
                })
                shapes.append({
                    "type": "line", "xref": "x", "yref": "y",
                    "x0": end + 0.5, "x1": end + 0.5, "y0": end + 0.5, "y1": n - 0.5,
                    "line": {"color": "#A67C52", "width": 1.2, "dash": "dash"},
                })
            start = end + 1
    else:
        buy_cnt = sum(1 for s in cols_ord if str((ev.get(s) or {}).get("decision") or "").upper() == "PLAN_BUY")
        if buy_cnt >= 2:
            # Subtle green guide framing the 매수 검토 group in lower-left block
            shapes.append({
                "type": "line", "xref": "x", "yref": "y",
                "x0": -0.5, "x1": buy_cnt - 0.5, "y0": buy_cnt - 0.5, "y1": buy_cnt - 0.5,
                "line": {"color": "#2C6E49", "width": 1.8},
            })
            shapes.append({
                "type": "line", "xref": "x", "yref": "y",
                "x0": buy_cnt - 0.5, "x1": buy_cnt - 0.5, "y0": buy_cnt - 0.5, "y1": n - 0.5,
                "line": {"color": "#2C6E49", "width": 1.5, "dash": "dot"},
            })

    fig.update_layout(
        title={
            "text": f"하삼각 상관표 ({label} · {color_mode} 정렬 · {label_mode} 강조)",
            "font": {"size": 13.5, "color": "#1F2421"},
        },
        annotations=annotations, shapes=shapes,
        plot_bgcolor="#FFFDF9", paper_bgcolor="#FFFDF9",
        height=440, margin={"l": 82, "r": 24, "t": 44, "b": 72},
        xaxis={"tickangle": -30, "color": "#554F46", "showgrid": False, "zeroline": False},
        yaxis={"autorange": "reversed", "color": "#554F46", "showgrid": False, "zeroline": False},
    )
    return fig, overlap_pairs


def render_charts_tab(bundle: dict[str, Any], currency: str) -> None:
    if "v46_chart_mode" not in st.session_state or st.session_state["v46_chart_mode"] not in CHART_QUESTIONS:
        st.session_state["v46_chart_mode"] = CHART_QUESTIONS[0]
    choice = st.session_state["v46_chart_mode"]
    q_cols = st.columns(len(CHART_QUESTIONS), gap="small")
    for idx, q_lbl in enumerate(CHART_QUESTIONS):
        with q_cols[idx]:
            st.button(
                q_lbl,
                key=f"v46_cq_{idx}",
                type="primary" if choice == q_lbl else "secondary",
                on_click=_cb_set_chart_mode,
                args=(q_lbl,),
                use_container_width=True,
            )

    if "v50_chart_color" not in st.session_state:
        st.session_state["v50_chart_color"] = "판정별"
    if "v50_chart_labels" not in st.session_state:
        st.session_state["v50_chart_labels"] = "주요만"
    color_mode = st.session_state["v50_chart_color"]
    label_mode = st.session_state["v50_chart_labels"]

    ohlcv_df = bundle["ohlcv_df"]
    ind_df = bundle["indicators_df"]
    swing_syms = bundle["swing_symbols"]
    mode, dd_thr, daily_cap, _, eval_map = _get_active_strategy_info(bundle)

    with st.container():
        st.markdown('<span class="sr-v50-card-marker"></span>', unsafe_allow_html=True)
        tc1, tc2, tc3 = st.columns([2.4, 1.35, 1.35], vertical_alignment="bottom")
        with tc1:
            sec_opt = st.selectbox("대상 섹터", ["전체 스윙 (낙폭 상위 30)", "전체 스윙 (100)"] + SECTOR_ORDER, index=0, key="v50_sc_sec")
        with tc2:
            with st.container():
                st.markdown('<span class="sr-seg-marker"></span>', unsafe_allow_html=True)
                cc1, cc2 = st.columns(2, gap="small")
                with cc1:
                    st.button("판정별", key="v50_cc_verdict", type="primary" if color_mode == "판정별" else "secondary", on_click=_cb_set_chart_color, args=("판정별",), use_container_width=True)
                with cc2:
                    st.button("섹터별", key="v50_cc_sector", type="primary" if color_mode == "섹터별" else "secondary", on_click=_cb_set_chart_color, args=("섹터별",), use_container_width=True)
        with tc3:
            with st.container():
                st.markdown('<span class="sr-seg-marker"></span>', unsafe_allow_html=True)
                lc1, lc2 = st.columns(2, gap="small")
                with lc1:
                    st.button("주요만", key="v50_lc_hero", type="primary" if label_mode == "주요만" else "secondary", on_click=_cb_set_chart_labels, args=("주요만",), use_container_width=True)
                with lc2:
                    st.button("전체", key="v50_lc_all", type="primary" if label_mode == "전체" else "secondary", on_click=_cb_set_chart_labels, args=("전체",), use_container_width=True)

        # Filter strictly Swing-only (zero Core tickers)
        if ind_df is None or ind_df.empty:
            st.info("지표 자료가 없습니다.")
            return
        sw_base = ind_df[ind_df["symbol"].astype(str).str.strip().str.upper().isin(set(swing_syms))].copy()
        sw_base["symbol"] = sw_base["symbol"].astype(str).str.strip().str.upper()
        if sec_opt == "전체 스윙 (100)":
            sub_ind = sw_base.copy()
        elif sec_opt.startswith("전체 스윙 (낙폭 상위"):
            sw_dd = sw_base[pd.to_numeric(sw_base["drawdown_52w_pct"], errors="coerce").notna()].copy() if "drawdown_52w_pct" in sw_base.columns else pd.DataFrame()
            if not sw_dd.empty:
                sw_dd["_dd_s"] = pd.to_numeric(sw_dd["drawdown_52w_pct"], errors="coerce")
                sub_ind = sw_dd.sort_values("_dd_s", ascending=True).head(30)
            else:
                sub_ind = sw_base.copy()
        else:
            sub_ind = sw_base[sw_base["symbol"].map(sector_of) == sec_opt].copy()

        active_buy_syms = [s for s in sub_ind["symbol"].tolist() if (eval_map.get(s) or {}).get("decision") == "PLAN_BUY"]
        summary_txt = ""
        guide_txt = "왼쪽 차트로 전체 종목 맥락을 보고, 오른쪽 리스트에서 구역 안 후보를 확인하세요."
        jump_candidates: list[str] = []
        fig: go.Figure | None = None
        zone_items: list[dict[str, Any]] = []
        zone_subtitle = ""

        if choice == "지금 싸졌나?":
            xs = pd.to_numeric(sub_ind["vol_20d_ann_pct"], errors="coerce").dropna() if "vol_20d_ann_pct" in sub_ind.columns else pd.Series(dtype=float)
            ys = pd.to_numeric(sub_ind["drawdown_52w_pct"], errors="coerce").dropna() if "drawdown_52w_pct" in sub_ind.columns else pd.Series(dtype=float)
            rank_df = sub_ind.copy()
            rank_df["_v"] = pd.to_numeric(rank_df["vol_20d_ann_pct"], errors="coerce") if "vol_20d_ann_pct" in rank_df.columns else float("nan")
            rank_df["_d"] = pd.to_numeric(rank_df["drawdown_52w_pct"], errors="coerce") if "drawdown_52w_pct" in rank_df.columns else float("nan")
            buy_rank = rank_df[rank_df["symbol"].isin(set(active_buy_syms))].sort_values(["_v", "_d"], ascending=[True, True], na_position="last")
            if not buy_rank.empty:
                jump_candidates = buy_rank["symbol"].head(3).tolist()
            else:
                jump_candidates = rank_df.sort_values(["_d", "_v"], ascending=[True, True], na_position="last")["symbol"].head(3).tolist()
            buy_names = ", ".join(ko_name(s) for s in jump_candidates) or "없음"
            summary_txt = f"<b>{html.escape(mode)}({_fmt_dd_thresh(dd_thr)})</b> 기준 매수 검토 <b>{len(active_buy_syms)}개</b> · 저변동·과낙폭 후보: {html.escape(buy_names)}"
            if not xs.empty and not ys.empty:
                zx0, zx1 = float(xs.min()), float(xs.median())
                zy0, zy1 = float(ys.min()), min(dd_thr, float(ys.median()))
                zone = (zx0, zx1, zy0, zy1, "저변동 · 과낙폭")
                zdf = rank_df[(rank_df["_v"] >= zx0) & (rank_df["_v"] <= zx1) & (rank_df["_d"] >= zy0) & (rank_df["_d"] <= zy1)].copy()
                zdf["_is_buy"] = zdf["symbol"].isin(set(active_buy_syms))
                zdf = zdf.sort_values(["_is_buy", "_v", "_d"], ascending=[False, True, True], na_position="last")
                for _, zr in zdf.iterrows():
                    zone_items.append({
                        "symbol": zr["symbol"],
                        "is_buy": bool(zr["_is_buy"]),
                        "metric_line": f"변동성 {float(zr['_v']):.1f}% · 낙폭 {float(zr['_d']):.1f}%",
                    })
            else:
                zone = None
            zone_subtitle = "저변동 · 과낙폭 구역 후보군"
            st.markdown(_insight_banner(summary_txt), unsafe_allow_html=True)
            fig, _ = build_depth_pin_scatter_v5(
                sub_ind, "vol_20d_ann_pct", "drawdown_52w_pct",
                "20일 변동성 (연환산 %)", "52주 낙폭 (%)",
                "위험·낙폭 분포",
                eval_map, mode, dd_thr=dd_thr, color_mode=color_mode, label_mode=label_mode,
                zone_rect=zone, zone_label_pos="top-right", y_is_pct=True,
            )
            guide_txt = "왼쪽 차트로 전체 종목을 보고, 오른쪽 리스트에서 저변동·과낙폭 후보만 겹침 없이 확인합니다."

        elif choice == "떨어지는 칼날인가?":
            m_df = _compute_scatter_metrics_from_ohlcv(ohlcv_df, sub_ind["symbol"].tolist())
            if not m_df.empty and "rsi14" in m_df.columns and "ret_20d" in m_df.columns:
                rsi_s = pd.to_numeric(m_df["rsi14"], errors="coerce")
                r20_s = pd.to_numeric(m_df["ret_20d"], errors="coerce")
                n_rsi = int((rsi_s < 35.0).sum())
                n_neg = int((r20_s < 0.0).sum())
                rk = m_df.assign(_rsi=rsi_s, _r20=r20_s).sort_values(["_rsi", "_r20"], ascending=[True, True], na_position="last")
                jump_candidates = rk["symbol"].head(3).tolist()
                names_txt = ", ".join(ko_name(s) for s in jump_candidates) or "없음"
                summary_txt = f"단기 과매도(RSI&lt;35) <b>{n_rsi}개</b> · 20일 하락 <b>{n_neg}개</b> · 반등 점검: {html.escape(names_txt)}"
                if r20_s.notna().any():
                    zx0, zx1 = 15.0, 35.0
                    zy0, zy1 = float(r20_s.min()), 0.0
                    zone = (zx0, zx1, zy0, zy1, "과매도 · 단기 반등 점검")
                    zdf = rk[(rk["_rsi"] >= zx0) & (rk["_rsi"] <= zx1) & (rk["_r20"] >= zy0) & (rk["_r20"] <= zy1)].copy()
                    zdf["_is_buy"] = zdf["symbol"].isin(set(active_buy_syms))
                    zdf = zdf.sort_values(["_is_buy", "_rsi", "_r20"], ascending=[False, True, True], na_position="last")
                    for _, zr in zdf.iterrows():
                        zone_items.append({
                            "symbol": zr["symbol"],
                            "is_buy": bool(zr["_is_buy"]),
                            "metric_line": f"RSI {float(zr['_rsi']):.1f} · 20일 {float(zr['_r20']):+.1f}%",
                        })
                else:
                    zone = None
            else:
                summary_txt = "단기 과매도 · 20일 탄력 집계 가능한 가격 이력이 부족합니다."
                zone = None
            zone_subtitle = "RSI 과매도 구간 진입 종목"
            st.markdown(_insight_banner(summary_txt), unsafe_allow_html=True)
            fig, _ = build_depth_pin_scatter_v5(
                m_df, "rsi14", "ret_20d",
                "RSI(14)", "최근 20일 수익률 (%)",
                "과매도 · 단기 탄력 분포",
                eval_map, mode, dd_thr=None, color_mode=color_mode, label_mode=label_mode,
                zone_rect=zone, zone_label_pos="top-left", y_is_pct=True,
            )
            guide_txt = "왼쪽 아래는 단기 과매도 구간입니다. 바닥 다지기와 거래량을 함께 확인하세요."

        elif choice == "평소보다 깊은 조정인가?":
            m_df = _compute_scatter_metrics_from_ohlcv(ohlcv_df, sub_ind["symbol"].tolist())
            if not m_df.empty and "avg_dd_1y" in m_df.columns and "cur_dd_1y" in m_df.columns:
                ax_s = pd.to_numeric(m_df["avg_dd_1y"], errors="coerce")
                cy_s = pd.to_numeric(m_df["cur_dd_1y"], errors="coerce")
                gap_s = cy_s - ax_s
                valid = ax_s.notna() & cy_s.notna()
                n_deep = int((gap_s[valid] < 0.0).sum())
                rk = m_df[valid].assign(_ax=ax_s[valid], _cy=cy_s[valid], _gap=gap_s[valid]).sort_values("_gap", ascending=True)
                jump_candidates = rk["symbol"].head(3).tolist()
                names_txt = ", ".join(ko_name(s) for s in jump_candidates) or "없음"
                summary_txt = f"1년 평균보다 깊은 조정(현재&lt;평균) <b>{n_deep}개</b> · 이례적 낙폭 확대: {html.escape(names_txt)}"
                d_min = float(min(ax_s[valid].min(), cy_s[valid].min())) if valid.any() else -50.0
                d_max = float(max(ax_s[valid].max(), cy_s[valid].max(), 0.0)) if valid.any() else 0.0
                diag_zone = (d_min, d_max, "평소보다 깊은 조정 (현재 < 평균)") if valid.any() else None
                zdf = rk[rk["_gap"] < 0.0].copy()
                zdf["_is_buy"] = zdf["symbol"].isin(set(active_buy_syms))
                zdf = zdf.sort_values(["_is_buy", "_gap"], ascending=[False, True], na_position="last")
                for _, zr in zdf.iterrows():
                    zone_items.append({
                        "symbol": zr["symbol"],
                        "is_buy": bool(zr["_is_buy"]),
                        "metric_line": f"현재 {float(zr['_cy']):.1f}% · 평소 {float(zr['_ax']):.1f}%",
                    })
            else:
                summary_txt = "1년 평균 낙폭 대비 비교 가능한 가격 이력이 부족합니다."
                diag_zone = None
            zone_subtitle = "1년 평균보다 깊이 눌린 종목"
            st.markdown(_insight_banner(summary_txt), unsafe_allow_html=True)
            fig, _ = build_depth_pin_scatter_v5(
                m_df, "avg_dd_1y", "cur_dd_1y",
                "1년 평균 낙폭 (%)", "현재 52주 낙폭 (%)",
                "평균 낙폭 대비 현재 조정 깊이",
                eval_map, mode, dd_thr=None, color_mode=color_mode, label_mode=label_mode,
                diag_lower_zone=diag_zone, y_is_pct=True,
            )
            guide_txt = "점선(y=x) 아래 삼각 음영일수록 과거 1년 평균보다 이례적으로 더 깊이 눌린 종목입니다."

        elif choice == "종목끼리 너무 겹치나?":
            # Keep active-strategy 매수 검토 stocks in the analysis slice so Card A always reflects them
            hm_pool: list[str] = []
            seen_hm: set[str] = set()
            for s in active_buy_syms + sub_ind["symbol"].tolist():
                u = str(s).strip().upper()
                if u and u not in seen_hm:
                    seen_hm.add(u)
                    hm_pool.append(u)
                if len(hm_pool) >= 12 and u not in set(active_buy_syms):
                    break

            corr_df, corr_cols, unique_pairs = _compute_correlation_analysis_v5(ohlcv_df, hm_pool)
            overlap_pairs = [p for p in unique_pairs if p[2] >= 0.70]
            overlap_pairs.sort(key=lambda x: x[2], reverse=True)
            div_pairs = sorted(unique_pairs, key=lambda x: x[2])

            buy_set = set(active_buy_syms)
            buy_pairs = [p for p in unique_pairs if p[0] in buy_set and p[1] in buy_set]
            buy_in_corr = [s for s in corr_cols if s in buy_set]

            # Dynamic 요약 banner based on TRUE unique upper-triangle (i < j) pairs
            if buy_pairs:
                max_buy = max(p[2] for p in buy_pairs)
                avg_buy = sum(p[2] for p in buy_pairs) / len(buy_pairs)
                if max_buy < 0.70:
                    buy_note = f"매수 검토 {len(buy_in_corr)}종목끼리는 모두 안전(최대 {max_buy:.2f})합니다."
                else:
                    buy_note = f"매수 검토 {len(buy_in_corr)}종목 중 겹침 주의(최대 {max_buy:.2f})가 있어 분산 확인이 필요합니다."
                stat_tail = f" · 매수 조합 평균 {avg_buy:.2f}"
            else:
                buy_note = f"매수 검토 {len(buy_in_corr)}종목으로 조합 겹침 비교 대상이 적습니다."
                stat_tail = ""
            summary_txt = f"0.70 이상 겹침 쌍 <b>{len(overlap_pairs)}개</b> · {html.escape(buy_note)}{html.escape(stat_tail)}"
            st.markdown(_insight_banner(summary_txt), unsafe_allow_html=True)

            # Card A: 오늘 매수 검토 조합 겹침
            st.markdown(_build_buy_combo_card_html(buy_in_corr, buy_pairs, mode), unsafe_allow_html=True)

            # Card B: 50/50 side-by-side Bento cards
            b_left, b_right = st.columns(2, gap="medium")
            with b_left:
                st.markdown(_build_top3_bento_card_html("겹침 주의 쌍 TOP 3 (0.70 이상)", overlap_pairs[:3], "risk"), unsafe_allow_html=True)
            with b_right:
                st.markdown(_build_top3_bento_card_html("분산 우수 쌍 TOP 3", div_pairs[:3], "div"), unsafe_allow_html=True)

            # Collapsed lower-triangle heatmap inside st.expander(expanded=False)
            st.markdown('<div style="height:10px;"></div>', unsafe_allow_html=True)
            with st.expander("원본 상관표 펼치기 (하삼각 히트맵 · 1.00 중복 제거)", expanded=False):
                hm_fig, _ = build_tile_correlation_heatmap_v5(
                    ohlcv_df, corr_cols, sec_opt,
                    eval_map=eval_map, color_mode=color_mode, label_mode=label_mode,
                )
                st.plotly_chart(hm_fig, width="stretch")

            # Link 3 bottom jump buttons to actual overlapping stocks first
            seen_j: set[str] = set()
            for a, b, _ in overlap_pairs:
                for s in (a, b):
                    if s not in seen_j:
                        seen_j.add(s)
                        jump_candidates.append(s)
                    if len(jump_candidates) >= 3:
                        break
                if len(jump_candidates) >= 3:
                    break
            if len(jump_candidates) < 3:
                for s in buy_in_corr + corr_cols:
                    if s not in seen_j:
                        seen_j.add(s)
                        jump_candidates.append(s)
                    if len(jump_candidates) >= 3:
                        break
            guide_txt = "상삼각 고유 쌍(i < j) 기준으로 1.00 중복을 제거했습니다. 0.70 이상 겹침 쌍을 먼저 점검하세요."

        elif choice == "시장 대비 누가 버티나?":
            m_df = _compute_scatter_metrics_from_ohlcv(ohlcv_df, sub_ind["symbol"].tolist())
            merged = sub_ind[["symbol", "vol_20d_ann_pct"]].merge(m_df, on="symbol", how="inner") if (not m_df.empty and "vol_20d_ann_pct" in sub_ind.columns) else pd.DataFrame()
            if not merged.empty and "ret_60d" in merged.columns:
                r60_s = pd.to_numeric(merged["ret_60d"], errors="coerce")
                vol_s = pd.to_numeric(merged["vol_20d_ann_pct"], errors="coerce")
                pos_df = merged[r60_s > 0.0].assign(_v=vol_s[r60_s > 0.0], _r=r60_s[r60_s > 0.0]).sort_values(["_v", "_r"], ascending=[True, False], na_position="last")
                n_pos = int(len(pos_df))
                if not pos_df.empty:
                    jump_candidates = pos_df["symbol"].head(3).tolist()
                else:
                    jump_candidates = merged.assign(_r=r60_s).sort_values("_r", ascending=False, na_position="last")["symbol"].head(3).tolist()
                names_txt = ", ".join(ko_name(s) for s in jump_candidates) or "없음"
                summary_txt = f"최근 60일 플러스 방어 <b>{n_pos}개</b> · 저변동 상대 강세: {html.escape(names_txt)}"
                if r60_s.notna().any() and vol_s.notna().any():
                    zx0, zx1 = float(vol_s.min()), float(vol_s.median())
                    zy0, zy1 = 0.0, max(5.0, float(r60_s.max()))
                    zone = (zx0, zx1, zy0, zy1, "저변동 · 상대 강세")
                    zdf = merged.assign(_v=vol_s, _r=r60_s)
                    zdf = zdf[(zdf["_v"] >= zx0) & (zdf["_v"] <= zx1) & (zdf["_r"] >= zy0) & (zdf["_r"] <= zy1)].copy()
                    zdf["_is_buy"] = zdf["symbol"].isin(set(active_buy_syms))
                    zdf = zdf.sort_values(["_is_buy", "_v", "_r"], ascending=[False, True, False], na_position="last")
                    for _, zr in zdf.iterrows():
                        zone_items.append({
                            "symbol": zr["symbol"],
                            "is_buy": bool(zr["_is_buy"]),
                            "metric_line": f"변동성 {float(zr['_v']):.1f}% · {float(zr['_r']):+.1f}%",
                        })
                else:
                    zone = None
            else:
                summary_txt = "60일 방어력 비교 가능한 가격 이력이 부족합니다."
                zone = None
            zone_subtitle = "저변동 · 상대 강세 구역 후보군"
            st.markdown(_insight_banner(summary_txt), unsafe_allow_html=True)
            fig, _ = build_depth_pin_scatter_v5(
                merged, "vol_20d_ann_pct", "ret_60d",
                "20일 변동성 (연환산 %)", "최근 60거래일 수익률 (%)",
                "변동성 대비 60일 방어력",
                eval_map, mode, dd_thr=None, color_mode=color_mode, label_mode=label_mode,
                zone_rect=zone, zone_label_pos="bottom-right", y_is_pct=True,
            )
            guide_txt = "왼쪽 차트로 전체 종목을 보고, 오른쪽 리스트에서 구역 안 후보만 겹침 없이 확인합니다."

        # Unified 70 : 30 Split Card for all 4 scatter views
        if fig is not None:
            col_chart, col_side = st.columns([7, 3], gap="medium", vertical_alignment="top")
            with col_chart:
                st.plotly_chart(fig, width="stretch")
            with col_side:
                _render_zone_side_panel(zone_items, zone_subtitle, choice, panel_height=435)

        # Footer bar: 보는 법 + 3 question-specific interactive 연구소 바로가기 pill buttons
        jump_candidates = (jump_candidates or active_buy_syms or sub_ind["symbol"].tolist())[:3]
        fc_l, fc_r = st.columns([3.0, 2.2], vertical_alignment="center")
        with fc_l:
            st.markdown(_guide_html(guide_txt), unsafe_allow_html=True)
        with fc_r:
            if jump_candidates:
                jcols = st.columns([1.2] + [1.0] * len(jump_candidates), gap="small", vertical_alignment="center")
                with jcols[0]:
                    st.markdown('<div style="font-size:12px;font-weight:700;color:#554F46;text-align:right;white-space:nowrap;">연구소 바로가기</div>', unsafe_allow_html=True)
                for idx, jsym in enumerate(jump_candidates):
                    with jcols[idx + 1]:
                        st.button(
                            ko_name(jsym)[:6],
                            key=f"v50_chart_jump_{choice}_{idx}_{jsym}",
                            on_click=_cb_jump_to_lab,
                            args=(jsym,),
                            use_container_width=True,
                        )


def render_filings_and_table_tab(bundle: dict[str, Any], currency: str) -> None:
    usd_krw = bundle.get("usd_krw")
    swing_syms = bundle["swing_symbols"]
    swing_set = set(swing_syms)
    ind_df = bundle["indicators_df"]
    mode, dd_thr, daily_cap, _, eval_map = _get_active_strategy_info(bundle)

    if "v50_ledger_sort" not in st.session_state:
        st.session_state["v50_ledger_sort"] = "낙폭 깊은 순"
    if "v50_ledger_only" not in st.session_state:
        st.session_state["v50_ledger_only"] = False
    if "v50_ledger_all" not in st.session_state:
        st.session_state["v50_ledger_all"] = False
    sort_mode = st.session_state["v50_ledger_sort"]
    only_action = bool(st.session_state["v50_ledger_only"])
    show_all = bool(st.session_state["v50_ledger_all"])

    with st.container():
        st.markdown('<span class="sr-v50-card-marker"></span>', unsafe_allow_html=True)
        # Single-row toolbar: 4 sort pill buttons + compact search + 매수·이상만 toggle pill
        tb1, tb2, tb3 = st.columns([3.6, 1.8, 1.1], vertical_alignment="center")
        with tb1:
            s_opts = ["낙폭 깊은 순", "변동성 낮은 순", "일간 반등 순", "거래량 활발 순"]
            scols = st.columns(4, gap="small")
            for idx, slbl in enumerate(s_opts):
                with scols[idx]:
                    st.button(
                        slbl, key=f"v50_lsort_{idx}",
                        type="primary" if sort_mode == slbl else "secondary",
                        on_click=_cb_set_ledger_sort, args=(slbl,),
                        use_container_width=True,
                    )
        with tb2:
            q = st.text_input("종목명·티커 검색", value="", placeholder="종목명·티커 검색", label_visibility="collapsed", key="v50_ledger_q").strip().lower()
        with tb3:
            st.button(
                "● 매수·이상만" if only_action else "○ 매수·이상만",
                key="v50_ledger_only_btn",
                type="primary" if only_action else "secondary",
                on_click=_cb_toggle_ledger_only,
                use_container_width=True,
            )

        if ind_df is None or ind_df.empty:
            st.info("표시할 지표 자료가 없습니다.")
        else:
            df = ind_df[ind_df["symbol"].astype(str).str.strip().str.upper().isin(swing_set)].copy()
            df["symbol"] = df["symbol"].astype(str).str.strip().str.upper()
            df["_code"] = df["symbol"].map(lambda s: str((eval_map.get(s) or {}).get("decision") or "SKIP").upper())
            df["_dd"] = pd.to_numeric(df.get("drawdown_52w_pct"), errors="coerce")
            df["_vol"] = pd.to_numeric(df.get("vol_20d_ann_pct"), errors="coerce")
            df["_ret1d"] = pd.to_numeric(df.get("ret_1d_pct") if "ret_1d_pct" in df.columns else df.get("daily_return_pct"), errors="coerce")
            df["_vr"] = pd.to_numeric(df.get("vol_ratio_20d"), errors="coerce")
            df["_warn"] = df["_dd"].isna() | df["_vol"].isna()

            if q:
                df = df[df.apply(lambda r: q in r["symbol"].lower() or q in ko_name(r["symbol"]).lower() or q in sector_of(r["symbol"]).lower(), axis=1)]
            if only_action:
                df = df[(df["_code"] == "PLAN_BUY") | df["_warn"]]

            if sort_mode == "변동성 낮은 순":
                df = df.sort_values("_vol", ascending=True, na_position="last")
            elif sort_mode == "일간 반등 순":
                df = df.sort_values("_ret1d", ascending=False, na_position="last")
            elif sort_mode == "거래량 활발 순":
                df = df.sort_values("_vr", ascending=False, na_position="last")
            else:
                df = df.sort_values("_dd", ascending=True, na_position="last")

            total_cnt = len(df)
            shown_df = df if show_all else df.head(25)

            st.markdown(
                '<div class="sr-ledger-thead">'
                '<div>종목</div><div class="c">판정</div><div class="r">현재가</div>'
                '<div class="r">일간</div><div class="r">52주 낙폭</div><div class="r">20일 변동성</div>'
                '<div class="r">거래량</div><div class="c"></div></div>',
                unsafe_allow_html=True,
            )

            if shown_df.empty:
                st.caption("조건에 맞는 종목이 없습니다.")
            else:
                for _, row in shown_df.iterrows():
                    sym = row["symbol"]
                    code = row["_code"]
                    v_lbl, v_fg, v_bg = _verdict_badge_style(code)
                    px = format_price(row.get("close"), currency, usd_krw)
                    r1d = _num(row["_ret1d"])
                    if r1d is None:
                        r1d_html = '<span style="color:#6B655B;">-</span>'
                    elif r1d >= 0:
                        r1d_html = f'<span style="color:#23533A;">▲ +{r1d:.2f}%</span>'
                    else:
                        r1d_html = f'<span style="color:#9E3E2E;">▼ {r1d:.2f}%</span>'

                    dd = _num(row["_dd"])
                    dd_txt = f"{dd:.1f}%" if dd is not None else "-"
                    dd_w = min(100.0, max(0.0, abs(dd) / 65.0 * 100.0)) if dd is not None else 0.0
                    vol_v = _num(row["_vol"])
                    vol_txt = f"{vol_v:.1f}%" if vol_v is not None else "-"
                    vr_v = _num(row["_vr"])
                    vr_txt = f"{vr_v:.2f}배" if vr_v is not None else "-"
                    warn_dot = '<span class="sr-ledger-warn" title="일부 지표 누락"></span>' if bool(row["_warn"]) else ""
                    row_cls = "sr-ledger-row sr-ledger-row-buy" if code == "PLAN_BUY" else "sr-ledger-row"

                    rc1, rc2 = st.columns([8.65, 0.85], vertical_alignment="center")
                    with rc1:
                        st.markdown(
                            f'<div class="{row_cls}">'
                            f'<div title="{html.escape(sym)}"><div class="sr-ledger-name">{html.escape(ko_name(sym))}{warn_dot}</div><div class="sr-ledger-sec">{html.escape(sector_of(sym))}</div></div>'
                            f'<div class="sr-ledger-ctr"><span class="sr-ledger-pill" style="color:{v_fg};background:{v_bg};">{html.escape(v_lbl)}</span></div>'
                            f'<div class="sr-ledger-num">{html.escape(px)}</div>'
                            f'<div class="sr-ledger-num">{r1d_html}</div>'
                            f'<div class="sr-ledger-num" style="color:#9E3E2E;">{html.escape(dd_txt)}<div class="sr-ledger-dd-bar"><div class="sr-ledger-dd-fill" style="width:{dd_w:.1f}%;"></div></div></div>'
                            f'<div class="sr-ledger-num">{html.escape(vol_txt)}</div>'
                            f'<div class="sr-ledger-num">{html.escape(vr_txt)}</div>'
                            f'</div>',
                            unsafe_allow_html=True,
                        )
                    with rc2:
                        st.button(
                            "연구소",
                            key=f"v50_lab_go_{sym}",
                            on_click=_cb_jump_to_lab,
                            args=(sym,),
                            use_container_width=True,
                        )

            st.caption(f"활성 전략: {mode} ({_fmt_dd_thresh(dd_thr)} · 일일 상한 {daily_cap}건) · 표시 중 {len(shown_df)} / {total_cnt}종목 · 종목명 위 호버 시 영문 티커 표시")
            if total_cnt > 25:
                st.button(
                    f"상위 25개만 보기 ▲" if show_all else f"전체 보기 ({total_cnt}종목) ▼",
                    key="v50_ledger_all_btn",
                    on_click=_cb_toggle_ledger_all,
                )

    st.markdown('<div class="sr-section-title" style="margin-top:18px;">스윙 주요 공시 (개별 기업)</div>', unsafe_allow_html=True)
    filings_df = bundle["filings_df"]
    umbrella_map = bundle["umbrella_map"]
    if filings_df is None or filings_df.empty:
        st.info("표시할 공시 자료가 없습니다.")
    else:
        fdf = filings_df.copy()
        fdf["symbol"] = fdf["symbol"].astype(str).str.strip().str.upper() if "symbol" in fdf.columns else ""
        fdf = fdf[fdf["symbol"].isin(swing_set)].copy()
        fdf["entity_type"] = fdf["entity_type"].astype(str).str.strip().str.lower() if "entity_type" in fdf.columns else ""
        is_umb = fdf.apply(lambda r: umbrella_map[r["symbol"]] if r["symbol"] in umbrella_map else (r["entity_type"] in {"etf", "umbrella_trust"}), axis=1)
        op_df = fdf[~is_umb].copy()
        umb_df = fdf[is_umb].copy()
        if not op_df.empty and "filing_date" in op_df.columns:
            op_df = op_df.sort_values(["filing_date", "symbol"], ascending=[False, True], na_position="last")
        st.markdown(build_filings_table_html(op_df.head(40)), unsafe_allow_html=True)
        if not umb_df.empty:
            cnts = umb_df.groupby("symbol").size().sort_index()
            st.caption("스윙 ETF 공시 요약: 총 " + str(len(umb_df)) + "건 (" + ", ".join(f"{ko_name(s)} {c}건" for s, c in cnts.head(10).items()) + ")")

def render_quiet_core_expander(bundle: dict[str, Any], currency: str) -> None:
    """장기 코어(11종목)를 메인 내비게이션과 분리해 페이지 맨 아래 조용한 접이식 영역에 격리합니다."""
    core_syms = bundle["core_symbols"]
    ind_df = bundle["indicators_df"]
    usd_krw = bundle.get("usd_krw")
    st.markdown('<div class="sr-core-footer-wrap">', unsafe_allow_html=True)
    with st.expander(f"장기 코어 별도 보기 ({len(core_syms)}종목)", expanded=False):
        st.caption("36년 적립식 DCA 전용 자산으로, 상단 민식이의 100 스윙 집계·차트·공시에서 완전히 제외됩니다.")
        top5 = get_core_top5_drawdown(ind_df, core_syms)
        if not top5.empty:
            st.plotly_chart(build_core_top5_bar(top5, currency, usd_krw), width="stretch")
        st.markdown(build_core_summary_table_html(ind_df, core_syms, currency, usd_krw), unsafe_allow_html=True)
        fdf_raw = bundle.get("filings_df")
        if fdf_raw is not None and not fdf_raw.empty and "symbol" in fdf_raw.columns:
            cf = fdf_raw[fdf_raw["symbol"].astype(str).str.strip().str.upper().isin(set(core_syms))].copy()
            if not cf.empty:
                st.caption(f"장기 코어 관련 공시: {len(cf)}건")
    st.markdown('</div>', unsafe_allow_html=True)


def main() -> None:
    st.set_page_config(page_title="Stock Radar — 민식이의 100", page_icon="🌿", layout="wide")
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

    bundle = load_all_bundle()

    with st.container():
        st.markdown('<span class="sr-masthead-card-marker"></span>', unsafe_allow_html=True)
        hdr_l, hdr_r = st.columns([5.3, 1.3], vertical_alignment="center")
        with hdr_l:
            st.markdown(build_masthead_html(bundle, subtitle="MINSIK 100 · SWING RESEARCH"), unsafe_allow_html=True)
        with hdr_r:
            if "v42_currency" not in st.session_state:
                st.session_state["v42_currency"] = "KRW"
            cur_val = st.session_state["v42_currency"]
            with st.container():
                st.markdown('<span class="sr-cur-seg-marker"></span>', unsafe_allow_html=True)
                cc1, cc2 = st.columns(2, gap="small")
                with cc1:
                    if st.button("KRW", key="v42_cur_krw", type="primary" if cur_val == "KRW" else "secondary", use_container_width=True):
                        st.session_state["v42_currency"] = "KRW"
                        st.rerun()
                with cc2:
                    if st.button("USD", key="v42_cur_usd", type="primary" if cur_val == "USD" else "secondary", use_container_width=True):
                        st.session_state["v42_currency"] = "USD"
                        st.rerun()
            currency = st.session_state["v42_currency"]

    if currency == "KRW" and not bundle.get("usd_krw"):
        currency = "USD"
        st.caption("실시간 환율을 불러오지 못해 USD로 표시합니다.")

    # 메인 내비게이션: 통합 샌드-아이보리 탭 트레이 (5개 필 버튼, DOM 독립)
    nav_tabs = ["홈", "스윙 점검", "종목 연구소", "차트 분석", "공시·전체표"]
    if "v42_active_tab" not in st.session_state or st.session_state["v42_active_tab"] not in nav_tabs:
        st.session_state["v42_active_tab"] = nav_tabs[0]
    active_tab = st.session_state["v42_active_tab"]

    with st.container():
        st.markdown('<span class="sr-nav-tray-marker"></span>', unsafe_allow_html=True)
        nav_cols = st.columns(5, gap="small")
        for idx, label in enumerate(nav_tabs):
            with nav_cols[idx]:
                if st.button(
                    label,
                    key=f"v46_nav_{idx}",
                    type="primary" if active_tab == label else "secondary",
                    use_container_width=True,
                ):
                    st.session_state["v42_active_tab"] = label
                    st.rerun()

    if active_tab == "홈":
        render_home_tab(bundle, currency)
    elif active_tab == "스윙 점검":
        render_swing_tab(bundle, currency)
    elif active_tab == "종목 연구소":
        render_research_lab_tab(bundle, currency)
    elif active_tab == "차트 분석":
        render_charts_tab(bundle, currency)
    else:
        render_filings_and_table_tab(bundle, currency)

    st.markdown(
        '<div class="sr-footer">민식이의 100 스윙 모니터링 도구 · 교육·검증용 참고 자료이며 투자 자문이나 매매 권유가 아닙니다.</div>',
        unsafe_allow_html=True,
    )
    render_quiet_core_expander(bundle, currency)


if __name__ == "__main__":
    main()
