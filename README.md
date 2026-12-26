# stock-radar

[![Daily Read-Only Stock Radar Collect](https://github.com/minsick6430/stock-radar-dashboard/actions/workflows/daily_collect.yml/badge.svg)](https://github.com/minsick6430/stock-radar-dashboard/actions/workflows/daily_collect.yml)
[![Streamlit Live Dashboard](https://img.shields.io/badge/Live%20Dashboard-Streamlit-0F2744?logo=streamlit&logoColor=white)](https://stock-radar-dashboard-brxamghaede72opefggl72.streamlit.app/)

미국 주식·ETF **24종목(장기 적립 코어 11 + 스윙 실험 13)**을 대상으로 일봉 시세, 리스크 지표, SEC 공시, 모의투자 `--dry-run` 계획을 매일 자동 수집·시각화하는 **완전 읽기 전용 리서치 모니터링 대시보드**입니다. 외부 주문 실행, API 키 노출, 개인 잔고 저장 없이 **GitHub Actions 서버리스 수집 → `data/cloud/` 경량 스냅샷 → Streamlit Community Cloud** 구조로 운영됩니다.

## 아키텍처 흐름

```mermaid
flowchart LR
    A["GitHub Actions (Tue-Sat 07:30 KST)"] --> B["Alpaca Market Data API v2 (IEX, split)"]
    A --> C["SEC EDGAR Filings (선택)"]
    B --> D["지표·스윙 dry-run·규칙 비교·모닝 브리핑"]
    C --> D
    D --> E["data/cloud/ 경량 스냅샷 (git push)"]
    E --> F["Streamlit Community Cloud (v2.2 읽기 전용)"]
```

- 자동 수집 스케줄: `cron: "30 22 * * 1-5"` (UTC 기준 월~금 22:30 = **화~토 07:30 KST**)
- 첫 GitHub Actions 실행: **36초 완료** (수동 `workflow_dispatch` 지원)
- 중복 실행 방지를 위해 로컬 Windows 작업 스케줄러(`StockRadarDailyCollect`)는 **`Disabled`** 상태로 유지합니다.

## 주요 기능 (White & Navy v2.2 · 5개 탭 / 5종 Plotly 차트)

| 탭 | 구성 및 차트 |
| --- | --- |
| **리서치 요약 (24종목)** | 상단 KPI 스트립, **변동성 vs 52주 낙폭 산점도** (코어 `#0F2744` vs 스윙 `#0D9488`, 판정 상태 색상 전환), 정렬 가능한 지표 테이블 |
| **기술적 차트 분석** | **캔들스틱 + SMA 20/50 + 거래량 서브차트** (`1M`~`ALL`), **낙폭 곡선 (Underwater Drawdown Area Chart)** |
| **분산·상대성과** | **일간 수익률 상관관계 히트맵** (`전체` / `장기 코어` / `스윙 실험`), **정규화 수익률 비교 (기준=100 멀티 라인)** |
| **스윙 실험 & 규칙 비교** | `paper_plan_swing_latest.json` 판정 배지(`PLAN_BUY` / `CAPPED` / `BLOCKED` / `SKIP`) 및 테이블, `conservative` / `baseline` / `active` 프리셋 비교 |
| **SEC 공시 & 브리핑** | 운영 기업·실물 신탁(GLD) 공시 원문 링크 테이블, Umbrella-trust ETF 공시 건수 요약, `morning_brief_latest.md` 렌더링 |

- **장기 코어 (11종목)**: `VOO`, `QQQM`, `NVDA`, `SCHD`, `JEPQ`, `GLD`, `VEU`, `PAVE`, `URA`, `NASA` *(short_history 자동 안내)*, `CPNG`
- **스윙 실험 (13종목)**: `MSFT`, `AMZN`, `AMD`, `AVGO`, `UNP`, `CAT`, `BRK.B`, `LLY`, `JNJ`, `XOM`, `WMT`, `IWM`, `TLT`

## 저장소 구조

```text
stock-radar-dashboard/
├── .github/workflows/
│   └── daily_collect.yml        # 서버리스 일일 읽기 전용 수집·스냅샷 푸시
├── .streamlit/
│   └── config.toml              # White & Navy 라이트 기관형 테마
├── config/
│   ├── tickers.json             # 장기 코어 11종목
│   ├── tickers_swing.json       # 스윙 실험 13종목
│   ├── sec_targets.json         # SEC 공시 대상 (코어)
│   ├── sec_targets_swing.json   # SEC 공시 대상 (스윙)
│   └── strategy_rules_swing.json
├── data/
│   └── cloud/                   # 읽기 전용 경량 스냅샷 (CSV/JSON/MD)
├── docs/
│   └── archive/                 # 단계별 구축 문서 보관
├── scripts/
│   ├── organize_docs.ps1        # 구버전 README_*.md 아카이브 정리 스크립트
│   └── publish_snapshot.ps1     # 로컬 수동 스냅샷 검증·푸시 보조 스크립트
├── src/
│   ├── dashboard.py             # Streamlit v2.2 대시보드 (로컬/클라우드 겸용)
│   ├── export_cloud_snapshot.py # data/cloud/ 스냅샷 내보내기
│   ├── fetch_bars.py            # Alpaca v2 일봉 수집 (feed=iex, adjustment=split)
│   ├── calc_indicators.py       # 수익률·변동성·낙폭 지표 계산
│   ├── fetch_filings.py         # SEC EDGAR 공시 수집 (선택)
│   ├── paper_sim.py             # 스윙 시뮬레이션 (--dry-run 전용)
│   ├── compare_rules.py         # conservative / baseline / active 규칙 비교
│   └── daily_brief.py           # 모닝 브리핑 생성
├── requirements.txt             # 대시보드 실행용 최소 의존성
├── requirements_collect.txt     # GitHub Actions 수집용 경량 의존성
├── .gitignore                   # .env / *.db / data/raw/ / logs/ 차단
└── README.md
```

## 보안 및 데이터 유의사항

- **시크릿 분리**: `.env`, API 키, 계좌 잔고, 원본 SQLite DB(`market.db`), `data/raw/`는 `.gitignore`로 차단되며 저장소에 포함되지 않습니다. API 키는 로컬 `.env`와 GitHub Repository Secrets(`APCA_API_KEY_ID`, `APCA_API_SECRET_KEY`, 선택 `SEC_USER_AGENT`)에만 보관합니다.
- **읽기 전용 보장**: 자동화 워크플로는 `paper_sim.py --dry-run`만 실행하며 실제 주문이나 모의 주문 제출(`--submit`)을 호출하지 않습니다.
- **IEX 데이터 이용 범위**: Alpaca `feed=iex` 기반 시세 스냅샷은 **비상업적 개인·소규모 리서치 열람** 용도로만 사용합니다.
- **면책 고지**: 본 프로젝트는 교육·검증용 로컬/클라우드 모니터링 도구이며 투자 자문이나 매매 권유가 아닙니다.

## 빠른 시작

### 1) 로컬 실행 (Windows PowerShell)

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\streamlit.exe run src\dashboard.py
```

### 2) 서버리스 클라우드 운영

1. [GitHub 저장소](https://github.com/minsick6430/stock-radar-dashboard) → **Actions** 탭 → **Daily Read-Only Stock Radar Collect** → `Run workflow`로 언제든 수동 실행할 수 있습니다.
2. 워크플로가 `data/cloud/`만 갱신·푸시하면 [라이브 대시보드](https://stock-radar-dashboard-brxamghaede72opefggl72.streamlit.app/)에 자동 반영됩니다.
3. 로컬 작업 스케줄러를 다시 사용하려면 `Enable-ScheduledTask -TaskName "StockRadarDailyCollect"`로 재활성화할 수 있습니다.

## 보관 문서 (`docs/archive/`)

`scripts/organize_docs.ps1` 실행 후 기존 단계별 문서는 아래 경로에 보관됩니다.

- [README_AUTO.md](docs/archive/README_AUTO.md) · [README_EXT.md](docs/archive/README_EXT.md) · [README_SWING.md](docs/archive/README_SWING.md)
- [README_PHASE2.md](docs/archive/README_PHASE2.md) · [README_PHASE3.md](docs/archive/README_PHASE3.md)
- [README_DASHBOARD.md](docs/archive/README_DASHBOARD.md) · [README_DASHBOARD_V2.md](docs/archive/README_DASHBOARD_V2.md)
- [README_CLOUD_DEPLOY.md](docs/archive/README_CLOUD_DEPLOY.md) · [README_GHA_SERVERLESS.md](docs/archive/README_GHA_SERVERLESS.md)
