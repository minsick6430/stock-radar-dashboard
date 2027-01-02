# stock-radar 아침 브리핑 (2026-12-31)
생성 시각: 2027-01-02 06:23 | 모드: 오프라인 읽기 전용 | 기준일: `2026-12-31`

## 1. 파이프라인 수집 상태
- **전체 상태**: `OK` | 종료(UTC): `2027-01-02T06:23:58Z` | 총 소요: `47.8초`
- **시세 수집**: 성공 `111`종목 / 실패 `0`종목
- **실패 종목**: 없음
- **단계별**: `github_actions_collect`=OK(47.8s)

## 2. 52주 낙폭 · 20일 연환산 변동성 상위 (Core vs Swing)
### Core (11종목)
- **52주 낙폭 상위 (깊은 순)**
  - `URA`: -52.15% (종가 29.765)
  - `NVDA`: -44.62% (종가 134.77)
  - `GLD`: -35.85% (종가 326.87)
  - `CPNG`: -23.69% (종가 18.3)
  - `PAVE`: -14.75% (종가 51.49)
  - `short_history` 제외: NASA
- **20일 연환산 변동성 상위**
  - `NVDA`: 69.29%
  - `NASA`: 40.27%
  - `URA`: 34.25%
  - `CPNG`: 30.50%
  - `QQQM`: 27.67%

### Swing (100종목)
- **52주 낙폭 상위 (깊은 순)**
  - `INTU`: -58.88% (종가 274.955)
  - `ORCL`: -55.64% (종가 111.01)
  - `HON`: -54.20% (종가 227.315)
  - `NKE`: -52.63% (종가 32.44)
  - `NOW`: -48.79% (종가 81.65)
- **20일 연환산 변동성 상위**
  - `AMD`: 82.04%
  - `MU`: 81.18%
  - `CRWD`: 70.52%
  - `SNPS`: 64.71%
  - `CDNS`: 63.75%

## 3. 스윙 `--dry-run` 판정 요약
- 기준일: `2027-01-02` | 일일 최대 주문 제한: `3`건 | 제출 주문: `0`건
- **PLAN_BUY (3)**: INTU, ORCL, HON
- **CAPPED (48)**: NKE, URA, NOW, CAT, MU, NVDA, CRM, NFLX, ADBE, QCOM, GLD, CDNS, BKNG, ETN, GOOGL, GS, FCX, MS, AMD, ISRG, LOW, WDAY, SYK, FDX, TMUS, SNPS, NOC, UNH, VST, CPNG, SLB, AXP, AVGO, NEM, HD, SCHW, PEP, TJX, MSFT, T, NEE, PLD, PFE, MCD, SPGI, O, TXN, ABT
- **BLOCKED (1)**: NASA

### 규칙 프리셋 비교 참고 (`rule_comparison_latest.json`)
| 프리셋 | 낙폭 기준 | 일일 캡 | PLAN_BUY | CAPPED | BLOCKED |
| --- | ---: | ---: | --- | ---: | ---: |
| `conservative` | -20.0% | 2 | INTU, ORCL | 31 | 0 |
| `baseline` | -15.0% | 3 | INTU, ORCL, HON | 44 | 0 |
| `active` | -10.0% | 4 | INTU, ORCL, HON, NKE | 58 | 0 |

## 4. 최근 SEC 공시 체크
- `filings_latest.csv` 파일이 없습니다.

## 5. 참고 표기
- 교육·검증용 참고 자료이며 투자 자문이나 매매 권유가 아닙니다. (API 호출·주문 제출 없음)
