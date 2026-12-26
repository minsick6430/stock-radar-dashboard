# stock-radar 로컬 리서치 대시보드 v2

기존 Windows `stock-radar/` 폴더의 수집·분석 산출물을 **White & Navy 리서치 리포트** 테마와 **5종 Plotly 인터랙티브 차트**로 조회하는 완전 읽기 전용 Streamlit 대시보드입니다.  
기존 스크립트, `.env`, API 키, 주문 제출 로직을 전혀 수정하거나 호출하지 않습니다.

## 포함 파일

- `.streamlit/config.toml`: White & Navy 라이트 기관형 테마 설정
- `src/dashboard.py`: 읽기 전용 Streamlit 대시보드 v2 (`streamlit`, `pandas`, `plotly` + 표준 라이브러리)
- `README_DASHBOARD_V2.md`: 설치 및 실행 안내 (본 문서)

## 설치 방법 (Windows PowerShell)

1. 압축을 풀어 기존 `stock-radar/` 폴더에 그대로 덮어쓰기(병합)합니다.  
   (기존 데이터 수집·시뮬레이션 스크립트는 유지됩니다.)
2. 가상환경에 `plotly`를 설치합니다. (`streamlit`이 아직 없다면 함께 설치하세요.)

```powershell
cd C:\path\to\stock-radar
.\.venv\Scripts\python.exe -m pip install plotly
```

*(최초 설치인 경우: `.\.venv\Scripts\python.exe -m pip install streamlit plotly`)*

## 실행 방법

### 방법 1: 바탕화면 실행 파일 사용 (권장)

기존 바탕화면의 `StockRadar_Dashboard.bat`를 더블클릭하면 v2 대시보드가 자동으로 실행됩니다.

### 방법 2: PowerShell 직접 실행

```powershell
cd C:\path\to\stock-radar
.\.venv\Scripts\streamlit.exe run src\dashboard.py
```

브라우저가 자동으로 열리지 않으면 `http://localhost:8501`로 접속하세요. 종료 시 PowerShell 창에서 `Ctrl + C`를 누릅니다.

## v2 주요 기능 (5종 Plotly 인터랙티브 차트)

1. **캔들스틱 + 이동평균(SMA20/50) + 거래량 서브차트** (`1M` / `3M` / `6M` / `1Y` / `ALL`)
2. **변동성 vs 52주 낙폭 산점도 (Risk–Drawdown Scatter)** (그룹별 / 스윙 판정 상태별 색상 전환)
3. **일간 수익률 상관관계 히트맵** (`전체(24)` / `장기 코어(11)` / `스윙 실험(13)`, 14종목 이하 수치 표시)
4. **정규화 수익률 비교 (기준=100 멀티 라인)** (종목 다중 선택 및 기간별 기준일 리베이스)
5. **낙폭 곡선 (Underwater Drawdown Area Chart)** (고점 대비 누적 낙폭 %, 비교 종목 지원)

## 유의 사항

- 본 대시보드는 교육·검증용 로컬 모니터링 도구이며 투자 자문이나 매매 권유가 아닙니다.
- 외부 API 호출, API 키 로드, 실제/모의 주문 제출 기능을 포함하지 않습니다.
