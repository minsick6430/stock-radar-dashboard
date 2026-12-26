# stock-radar GitHub Actions 서버리스 자동 수집 가이드 (v1)

Windows PC가 꺼져 있어도 **매주 화~토 오전 07:30 KST (`cron: "30 22 * * 1-5"` UTC)**에 GitHub Actions가 24종목 읽기 전용 수집·지표·스윙 `--dry-run`·스냅샷 내보내기(`data/cloud/`)를 자동 실행하고, `main` 브랜치에 푸시하여 Streamlit Community Cloud 대시보드를 자동 갱신합니다.

- **포함 파일**:
  - `.github/workflows/daily_collect.yml`
  - `requirements_collect.txt`
  - `README_GHA_SERVERLESS.md`
- **보안 원칙**: `.env`, `market.db`, `data/raw/`, 개인 잔고, 실거래 주문 기능 없음 (`paper_sim.py --dry-run` 전용).

---

## Step 1. GitHub Secrets 등록

`minsick6430/stock-radar-dashboard` 저장소 → **Settings → Secrets and variables → Actions → New repository secret**에서 아래 항목을 등록하세요.

| Secret 이름 | 필수 여부 | 설명 |
| --- | --- | --- |
| `APCA_API_KEY_ID` | 필수 | Alpaca **Paper** API Key ID (`fetch_bars.py` / `paper_sim.py`용) |
| `APCA_API_SECRET_KEY` | 필수 | Alpaca **Paper** Secret Key |
| `SEC_USER_AGENT` | 권장 | 예: `MyStockRadar myname@email.com` (`fetch_filings.py`용, 미등록 시 SEC 공시 단계만 자동 건너뜀) |

*(참고: 워크플로가 `APCA_API_KEY_ID`/`APCA_API_SECRET_KEY`를 `ALPACA_API_KEY`/`ALPACA_SECRET_KEY` 환경변수에도 함께 매핑하므로, 스크립트 버전에 관계없이 안전하게 동작합니다. 값은 로그에 절대 출력되지 않습니다.)*

---

## Step 2. 수집 스크립트 및 워크플로 푸시

압축을 `stock-radar/` 폴더에 푼 뒤, **수집 코드·설정·워크플로만** 안전하게 커밋·푸시합니다(`.env`, `*.db`, `data/raw/`는 `.gitignore`로 차단됨).

```powershell
cd C:\path\to\stock-radar
git status
# .env, market.db, data/raw/ 가 목록에 없는지 반드시 확인하세요!

git add .github/workflows/daily_collect.yml requirements_collect.txt config/ src/fetch_bars.py src/calc_indicators.py src/fetch_filings.py src/paper_sim.py src/compare_rules.py src/daily_brief.py src/export_cloud_snapshot.py
git commit -m "ci: add serverless daily read-only collection workflow"
git push origin main
```

---

## Step 3. Actions 탭 수동 1회 테스트

1. GitHub 저장소의 **Actions** 탭을 엽니다.
2. 왼쪽 목록에서 **Daily Read-Only Stock Radar Collect**를 클릭합니다.
3. 오른쪽 **Run workflow** → **Run workflow**를 클릭해 1회 수동 실행합니다.
4. 모든 단계가 초록색 체크로 완료되고 `data/cloud/` 커밋이 자동 생성되는지 확인합니다.

---

## Step 4. 로컬 Windows 작업 스케줄러 비활성화

GitHub Actions 첫 성공을 확인한 뒤, 중복 실행을 피하려면 Windows PowerShell(관리자 권한 권장)에서 기존 스케줄러를 비활성화하세요.

```powershell
# 비활성화
Disable-ScheduledTask -TaskName "StockRadarDailyCollect"

# 필요 시 언제든 재활성화
Enable-ScheduledTask -TaskName "StockRadarDailyCollect"
```

---

## 주의사항

- **Public 저장소 보안 확인**: `stock-radar-dashboard`가 Public 저장소인 경우, 커밋되는 `paper_sim.py`·`config/`·`data/cloud/`에 개인 계좌 번호나 잔고 정보가 포함되지 않았는지 확인하세요(기본 키트에는 일절 포함되지 않습니다). 가능하면 **Private** 저장소 사용을 권장합니다.
- **무료 사용량**: GitHub Actions 무료 한도(Private 저장소 월 2,000분) 기준, 본 워크플로는 1회 약 1~2분 내외로 한도 내에서 넉넉하게 운영됩니다.
- **면책 고지**: 본 파이프라인은 교육·검증용 읽기 전용 데이터 수집 도구이며 투자 자문이나 실거래 주문 기능을 제공하지 않습니다.
