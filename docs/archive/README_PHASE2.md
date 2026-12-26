# Stock Radar — Phase 2: SEC EDGAR 공시·실적 모니터링 모듈

기존 `stock-radar/` 폴더의 Phase 1 스크립트(`fetch_bars.py`, `calc_indicators.py`)를 수정하지 않고 그대로 추가하는 모듈입니다.

## 포함된 파일
- `.env.phase2.example` — `.env`에 추가할 `SEC_USER_AGENT` 예시(실제 이메일·API 키 미포함)
- `config/sec_targets.json` — 11개 종목의 SEC.gov 검증 CIK 및 유형별 감시 양식(`equity`, `grantor_trust`, `etf`)
- `src/fetch_filings.py` — Fair Access(초당 5회 이하) 준수, 429/5xx 백오프, 감사 로그, SQLite upsert, CSV 출력

## 설치 방법
1. ZIP 압축을 기존 `stock-radar/` 폴더에 풉니다.
2. 기존 `.env` 파일에 아래 한 줄을 추가하고 실제 연락처 이메일로 수정합니다.
   ```dotenv
   SEC_USER_AGENT=StockRadar/1.0 your-email@example.com
   ```
   (추가 pip 패키지 설치는 필요 없습니다.)

## Windows PowerShell 실행 방법
```powershell
cd stock-radar

# 1) 스모크 테스트 (NVDA + CPNG만 먼저 검증)
python src\fetch_filings.py --smoke

# 2) 전체 11개 종목 실행
python src\fetch_filings.py --all

# 3) 출력 파일 확인
Get-Content data\raw\sec_audit.jsonl -Tail 5
Import-Csv data\processed\filings_latest.csv | Select-Object -First 10 | Format-Table -AutoSize
```

## 출력 및 주의사항
- `data/raw/sec_audit.jsonl` — 호출 시각(UTC), 티커, CIK, HTTP 상태, 응답 SHA-256, 매칭 건수 기록
- `data/processed/market.db` — 기존 DB 내 `filings` 테이블에 `(symbol, accession_number)` 복합 기본키로 멱등 upsert
- `data/processed/filings_latest.csv` — 최신 공시 목록 내보내기
- **우산 신탁(umbrella trust) 주의**: `PAVE`와 `URA`는 Global X Funds(`0001432353`) CIK를 공유하며, ETF 신탁 CIK 응답에는 형제 펀드 공시도 포함됩니다. 후속 읽기 전용 AI 요약 단계에서 본문 또는 `series_id` 기준으로 해당 펀드 섹션을 식별하세요.
