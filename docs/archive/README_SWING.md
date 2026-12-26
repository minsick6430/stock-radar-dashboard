# 중단타(Swing) 13종목 Paper 테스트 가이드

기존 장기 적립식(11종목) 설정과 파일은 그대로 유지하면서, 별도의 **13종목 중단타 워치리스트**(`MSFT`, `AMZN`, `AMD`, `AVGO`, `UNP`, `CAT`, `BRK.B`, `LLY`, `JNJ`, `XOM`, `WMT`, `IWM`, `TLT`)를 모의투자 시뮬레이션으로 실행하는 패키지입니다.

## 1. 포함된 파일

- `config/tickers_swing.json` : 중단타 13종목 및 한국어 역할 설명
- `config/sec_targets_swing.json` : SEC.gov 검증 CIK 매핑 (`BRK.B`는 `0001067983` 공유, `IWM`/`TLT`는 iShares Trust `0001100663`)
- `config/strategy_rules_swing.json` : 교육용 규칙 (`paper_only: true`, 최대 `$10`, 일 `3건`, 깊은 낙폭 우선)
- `src/paper_sim.py` : 업데이트된 시뮬레이션 엔진
  - `drawdown_52w_pct` 오름차순(가장 깊은 낙폭 우선) 정렬 후 `max_orders_per_day` 제한 적용
  - `BRK.B`의 점(`.`)을 제거해 `client_order_id`는 `sr-YYYYMMDD-BRKB-BUY`, API `symbol`은 `BRK.B` 원본 유지
  - `--rules`, `--out-prefix` 옵션 지원 (기존 CLI 플래그와 100% 호환)

## 2. Windows PowerShell 실행 순서

기존 `stock-radar/` 폴더에 압축을 푼 뒤 아래 명령어를 순서대로 실행하세요. (기존 `.env`는 덮어쓰지 마세요.)

### ① 워치리스트·규칙 확인
```powershell
Get-Content config/tickers_swing.json -Encoding UTF8
Get-Content config/strategy_rules_swing.json -Encoding UTF8
```

### ② Swing 전용 Dry-Run (주문 0건, 기존 파일 보존)
```powershell
python src/paper_sim.py --dry-run --rules config/strategy_rules_swing.json --out-prefix swing
```
- 결과 파일: `data/processed/paper_plan_swing_latest.json`
- 감사 로그: `data/raw/paper_audit_swing.jsonl`

### ③ 생성된 계획 확인
```powershell
Get-Content data/processed/paper_plan_swing_latest.json -Encoding UTF8
```

### ④ (선택) Human-in-the-Loop Paper 주문 제출
```powershell
python src/paper_sim.py --submit --rules config/strategy_rules_swing.json --out-prefix swing
```
화면의 주문 목록을 확인하고 정확히 `YES` 를 입력해야만 전송됩니다.
