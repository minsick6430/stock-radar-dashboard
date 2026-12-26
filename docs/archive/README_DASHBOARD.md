# stock-radar 로컬 읽기 전용 대시보드 (v1)

기존 Windows `stock-radar/` 폴더의 수집·분석 산출물을 브라우저에서 확인하기 위한 **완전 읽기 전용 Streamlit 대시보드**입니다.  
기존 스크립트, `.env`, API 키, 주문 제출 로직을 전혀 건드리지 않습니다.

## 포함 파일

- `src/dashboard.py`: 읽기 전용 Streamlit 대시보드 (`streamlit` + `pandas` + 표준 라이브러리만 사용)
- `scripts/run_dashboard.ps1`: `.venv\Scripts\streamlit.exe` 고정 실행 런처
- `README_DASHBOARD.md`: 설치 및 실행 안내 (본 문서)

## 설치 방법 (Windows PowerShell)

1. 압축을 풀어 기존 `stock-radar/` 폴더 안에 그대로 덮어쓰기(추가)합니다.  
   (기존 스크립트는 중복 파일이 없으므로 변경되지 않습니다.)
2. `stock-radar/` 폴더에서 가상환경을 활성화하거나 `.venv`의 pip로 `streamlit`만 설치합니다.

```powershell
cd C:\path\to\stock-radar
.\.venv\Scripts\python.exe -m pip install streamlit
```

## 실행 방법

### 방법 1: 직접 실행 (가장 간단)

```powershell
.\.venv\Scripts\streamlit.exe run src\dashboard.py
```

### 방법 2: PowerShell 런처 사용

인터넷에서 다운로드한 `.ps1` 파일은 Windows 보안 정책에 따라 차단이 걸릴 수 있습니다. 최초 1회 아래 명령으로 차단을 해제한 뒤 실행하세요.

```powershell
Unblock-File -Path .\scripts\run_dashboard.ps1
.\scripts\run_dashboard.ps1
```

기본 포트(`8501`)가 사용 중이라면 포트를 지정할 수 있습니다.

```powershell
.\scripts\run_dashboard.ps1 -Port 8502
```

브라우저가 자동으로 열리지 않으면 주소창에 `http://localhost:8501`을 입력하세요. 종료할 때는 PowerShell 창에서 `Ctrl + C`를 누릅니다.

## 참조하는 로컬 파일 (모두 읽기 전용, 선택 파일 누락 시 자동 안내)

- `data/processed/last_run_status.json`
- `data/processed/indicators_latest.csv`
- `data/processed/market.db` (`bars` 테이블, SQLite 읽기 전용 URI 모드)
- `data/processed/filings_latest.csv`
- `data/processed/paper_plan_swing_latest.json`
- `data/processed/rule_comparison_latest.json`
- `data/processed/morning_brief_latest.md`
- `config/tickers.json`, `config/tickers_swing.json`

## 유의 사항

- 본 도구는 교육·검증용 로컬 모니터링 도구이며 투자 자문이나 매매 권유가 아닙니다.
- 외부 API 호출, API 키 로드, 실제/모의 주문 제출 기능을 포함하지 않습니다.
