# Phase 3: Alpaca Paper 전략 시뮬레이션 가이드

이 패키지는 기존 Windows 로컬 Python `stock-radar/` 프로젝트(Phase 1 Alpaca 일봉 지표 + Phase 2 SEC EDGAR 공시)에 그대로 얹어서 사용하는 **모의투자(Paper Trading) 시뮬레이션 모듈**입니다.

> **주의 (교육 및 시뮬레이션 전용)**  
> 이 코드와 `config/strategy_rules.json` 의 조건 값은 교육·검증용 예시 규칙이며, **투자 자문이나 매매 권유가 아닙니다.** 실제 주문(Live Trading)은 하드 가드로 원천 차단되어 있으며, 기본 실행 모드는 주문을 전혀 보내지 않는 `--dry-run` 입니다.

## 1. 파일 구성

기존 `stock-radar/` 폴더에 압축을 풀어 아래 위치에 배치합니다.

- `config/strategy_rules.json` : 모의투자 한도 및 규칙 템플릿 (`paper_only: true`, 종목당 최대 `$10`, 일일 최대 `3건`, `short_history` 차단)
- `src/paper_sim.py` : 계좌 읽기 전용 확인, 드라이런 계획 생성, `YES` 확인 후 Paper 주문 제출 스크립트
- `README_PHASE3.md` : 실행 가이드

기존 `.env` 파일은 덮어쓰지 말고 유지하세요. `.env` 에는 아래 키가 필요합니다.

```env
ALPACA_PAPER_BASE_URL=https://paper-api.alpaca.markets
APCA_API_KEY_ID=your_paper_key_id
APCA_API_SECRET_KEY=your_paper_secret_key
```

## 2. Windows PowerShell 실행 순서

프로젝트 루트(`stock-radar/`)로 이동한 뒤 가상환경을 활성화하고 순서대로 실행하세요.

### ① Paper 계좌·포지션 읽기 전용 확인
```powershell
python src/paper_sim.py --check-account
```

### ② Dry-Run 실행 (기본값, 주문 0건)
플래그 없이 실행해도 자동으로 `--dry-run` 으로 동작합니다.
```powershell
python src/paper_sim.py
# 또는 명시 실행
python src/paper_sim.py --dry-run
```
- 입력: `data/processed/indicators_latest.csv`, `data/processed/filings_latest.csv` (최근 7일 `8-K`/`10-Q`/`10-K` 공시는 **검토용 참고 플래그**로만 표시되며 매매 트리거로 사용하지 않습니다.)
- 출력: `data/processed/paper_plan_latest.json`, `data/raw/paper_audit.jsonl`, `data/raw/paper_sim.db`

### ③ 생성된 계획 JSON 확인
```powershell
Get-Content data/processed/paper_plan_latest.json -Encoding UTF8
```

### ④ (선택) Human-in-the-Loop Paper 주문 제출
계획된 주문 내역을 직접 검토한 뒤, 실제 Paper 모의투자 계좌로 보내고 싶을 때만 실행합니다. 화면에 표시된 주문 목록을 확인하고 정확히 `YES` 를 입력해야만 전송됩니다.
```powershell
python src/paper_sim.py --submit
```

## 3. 보안 및 안전장치

- `ALPACA_PAPER_BASE_URL` 이 `https://paper-api.alpaca.markets` 가 아니면 즉시 실행을 중단합니다.
- API 키와 시크릿 값은 로그, 터미널, JSON, SQLite 어디에도 출력하거나 저장하지 않습니다.
- `client_order_id` (`sr-YYYYMMDD-SYMBOL-BUY`)로 멱등성을 보장하고, `notional` 주문은 Alpaca 규정에 맞춰 `time_in_force="day"` 로 고정합니다.
- `require_history_ok: true` 설정으로 `short_history` 종목(예: `NASA`)은 52주 낙폭 트리거에서 자동 차단됩니다.
