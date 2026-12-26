# stock-radar 확장팩 v1 (`stock-radar-extensions-v1`)

기존 Windows 로컬 `stock-radar/` 폴더의 **정상 작동 중인 스크립트는 수정하지 않고** 그대로 덮어 넣어 사용하는 읽기 전용 확장팩입니다.

- 실제 `.env`, API 키, 계좌 잔고 정보는 포함되어 있지 않습니다.
- 두 Python 스크립트 모두 외부 API 호출이나 주문 제출을 하지 않습니다.

## 1. 포함 파일

| 경로 | 설명 |
| :--- | :--- |
| `src/compare_rules.py` | 스윙 13종목 대상 3개 규칙 프리셋(`conservative` / `baseline` / `active`) 비교 시뮬레이션 |
| `src/daily_brief.py` | 로컬 산출물만 읽어 한국어 아침 브리핑(`morning_brief_latest.md`) 생성 |
| `docs/SCM_PATTERN_MAP.md` | `stock-radar` → SCM 구매·재고 리스크 레이더 1:1 아키텍처 매핑 청사진 |
| `README_EXT.md` | 설치 및 PowerShell 실행 안내서 |

## 2. 설치 방법

압축을 푼 뒤 아래 3개 폴더/파일을 기존 `stock-radar/` 루트 폴더에 복사합니다.
기존 `fetch_bars.py`, `calc_indicators.py`, `fetch_filings.py`, `paper_sim.py`, `run_daily.py`는 건드리지 않습니다.

## 3. Windows PowerShell 실행 명령어

`stock-radar` 루트 폴더(`.venv` 활성화 상태)에서 아래 순서대로 실행하세요.

```powershell
# 1) 3개 규칙 프리셋 비교 시뮬레이션 (주문 미제출)
python src/compare_rules.py

# 2) 오프라인 읽기 전용 아침 브리핑 생성
python src/daily_brief.py

# 3) 생성된 브리핑 UTF-8 확인
Get-Content data/processed/morning_brief_latest.md -Encoding UTF8
```

## 4. 생성 산출물

- `data/processed/rule_comparison_latest.csv`
- `data/processed/rule_comparison_latest.json`
- `data/processed/morning_brief_latest.md`

> 참고: 모든 출력은 교육·검증용 시뮬레이션 및 모니터링 자료이며 투자 자문이나 매매 권유가 아닙니다.
