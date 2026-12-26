# stock-radar 일일 자동 수집 실행기 (`stock-radar-auto-v1`)

기존 `stock-radar/` 폴더(Windows `.venv` 환경)에 그대로 압축을 풀어 덮어쓰기 없이 추가하는 일일 자동 데이터 수집 및 플래닝 패키지입니다.

## 안전 안내
- 이 패키지는 **읽기 전용 데이터 수집과 `--dry-run` 플래닝 전용**입니다.
- **실거래 또는 페이퍼(Paper) 주문은 절대 자동 제출되지 않습니다.** (`--submit` 플래그 사용 금지)
- `.env` API 키·시크릿·개인 잔고 정보는 로그(`data/raw/daily_run.log`)나 상태 파일(`data/processed/last_run_status.json`)에 절대 기록되지 않습니다.

## 포함 파일
```text
scripts/
├── run_daily.py          # .venv 고정 순차 실행기 (락파일, 로깅, 상태 JSON)
├── run_daily.ps1         # 작업 경로 고정 PowerShell 래퍼
├── register_task.ps1     # Windows 작업 스케줄러 등록 (화~토 07:30 KST)
└── unregister_task.ps1   # Windows 작업 스케줄러 제거
README_AUTO.md            # 본 안내 문서
```

## 1. 수동 스모크 테스트 (최초 1회 권장)
`stock-radar/` 루트 폴더에서 PowerShell을 열고 실행합니다.

```powershell
.\scripts\run_daily.ps1
```

실행 단계:
1. `src/fetch_bars.py --symbol <SYM>` (`config/tickers.json` + `config/tickers_swing.json` 중복 제거 후 전체 24개 종목 순차 실행)
2. `src/calc_indicators.py`
3. `src/fetch_filings.py --all` (SEC EDGAR 일시적 rate-limit 시에도 전체 작업을 실패 처리하지 않고 `WARN` 기록)
4. `src/paper_sim.py --dry-run --rules config/strategy_rules_swing.json --out-prefix swing`

## 2. 실행 상태 및 로그 확인
```powershell
Get-Content data/processed/last_run_status.json -Encoding UTF8
Get-Content data/raw/daily_run.log -Tail 40 -Encoding UTF8
```

종료 코드 기준:
- `0` (`OK`): 모든 단계 정상 완료
- `2` (`PARTIAL`): 일부 종목 시세 실패 또는 `fetch_filings` 경고 발생 (나머지 단계 완료)
- `1` (`FAILED`): 전체 시세 실패, 지표 계산 실패 또는 `paper_sim.py` 실패

중복 실행 방지를 위해 `data/raw/.run_daily.lock` 락파일을 사용하며, 60분이 지난 stale 락은 자동으로 해제됩니다.

## 3. 자동 스케줄 등록 (화~토 07:30 KST)
미국 장(월~금) 마감 후인 매주 **화~토 오전 07:30 (로컬 시간 / KST)** 에 자동 실행되도록 등록합니다.
비밀번호를 저장하지 않으며(`Interactive` 로그온), PC가 꺼져 있거나 절전 상태여서 놓친 실행은 복귀 시 자동 수행됩니다(`-StartWhenAvailable`).

```powershell
.\scripts\register_task.ps1
```

## 4. 스케줄 확인 및 제거
등록 상태 확인:
```powershell
Get-ScheduledTask -TaskName StockRadarDailyCollect
```

스케줄 제거 (명령 1줄):
```powershell
.\scripts\unregister_task.ps1
```
