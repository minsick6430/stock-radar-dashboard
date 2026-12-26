# stock-radar GitHub + Streamlit Community Cloud 배포 가이드 (v1)

로컬 `stock-radar`의 **읽기 전용 리서치 대시보드(v2.2)**를 GitHub Private 저장소와 Streamlit Community Cloud에 안전하게 배포하기 위한 가이드입니다.  
`.env`, API 키, 원본 `market.db`, `data/raw/`, 계좌 잔고, 주문 코드는 **절대 업로드하지 않습니다.**

---

## 1. GitHub Private 저장소 생성

1. GitHub에 로그인한 뒤 **New repository**를 클릭합니다.
2. Repository name: 예) `stock-radar-dashboard`
3. **반드시 `Private` 선택** (공개 저장소 금지).
4. `Add a README file` / `.gitignore`는 체크하지 말고 생성합니다(키트 파일 사용).

---

## 2. `.gitignore` 확인 후 첫 Push (Windows PowerShell)

1. `stock-radar-cloud-v1.zip`을 기존 `stock-radar/` 폴더에 병합(덮어쓰기)합니다.
2. 먼저 안전한 읽기 전용 스냅샷(`data/cloud/`)을 생성합니다.

```powershell
cd C:\path\to\stock-radar
.\.venv\Scripts\python.exe src\export_cloud_snapshot.py
```

3. Git 저장소를 초기화하고 **민감 파일이 제외되었는지 반드시 확인**한 뒤 첫 Push를 진행합니다.

```powershell
git init
git status
# .env, *.db, data/raw/, logs/, .venv/ 가 목록에 없어야 합니다!

git add .gitignore requirements.txt .streamlit/config.toml config/tickers.json config/tickers_swing.json config/sec_targets.json config/sec_targets_swing.json src/dashboard.py src/export_cloud_snapshot.py scripts/publish_snapshot.ps1 data/cloud/ README_CLOUD_DEPLOY.md
git commit -m "feat: initial read-only stock-radar cloud dashboard"
git branch -M main
git remote add origin https://github.com/<본인ID>/stock-radar-dashboard.git
git push -u origin main
```

---

## 3. Streamlit Community Cloud 연결 및 비공개 공유

1. [share.streamlit.io](https://share.streamlit.io/)에 GitHub 계정으로 로그인합니다.
2. **Create app** → **Yup, I have an app** 선택:
   - **Repository**: `<본인ID>/stock-radar-dashboard`
   - **Branch**: `main`
   - **Main file path**: `src/dashboard.py`
3. **Deploy!** 클릭 (Secrets 입력란은 비워 둡니다 — API 키가 전혀 필요 없습니다).
4. 배포 완료 후 우측 하단 **Settings → Sharing**에서 **Only specific people can view this app**을 선택하고 초대할 이메일 주소만 등록해 비공개로 공유합니다.

---

## 4. 매일 자동 갱신 연동

로컬 데이터 수집(`run_daily.py`) 이후 아래 스크립트를 실행하면 `data/cloud/` 스냅샷만 재생성·검증·커밋·푸시합니다.

```powershell
Unblock-File -Path .\scripts\publish_snapshot.ps1
.\scripts\publish_snapshot.ps1 -DryRun   # 사전 확인 (선택)
.\scripts\publish_snapshot.ps1           # 실제 스냅샷 푸시
```

Windows 작업 스케줄러의 기존 일일 수집 배치 마지막 줄에 `publish_snapshot.ps1` 호출을 추가하면 클라우드 대시보드도 매일 자동 갱신됩니다.

---

## 5. 주의사항

- **데이터 이용 범위**: IEX 기반 시세 스냅샷은 **소규모 비상업·개인/초대자 리서치 공유** 용도로만 사용하세요.
- **보안 원칙**: `.env`, API 키, 계좌 잔고, 실제/모의 주문 스크립트는 절대 GitHub에 커밋하지 마세요.
- **면책 고지**: 본 대시보드는 교육·검증용 읽기 전용 모니터링 도구이며 투자 자문이나 매매 권유가 아닙니다.
