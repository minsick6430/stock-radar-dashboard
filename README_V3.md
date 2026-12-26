# Stock Radar v3 안내

차분한 White & Navy 리서치 허브 구성에 **전체 한국어 UI**와 **모바일 간편보기 페이지**를 더한 v3 업데이트입니다.  
기존 `data/cloud/`(및 `snapshot_meta.json`), 로컬 `market.db`·`data/processed/`와 100% 호환됩니다.

## 포함 파일

- `src/dashboard.py`: PC 메인 앱 (4개 탭: `홈`, `스윙 점검`, `차트 분석`, `공시·전체표`)
- `src/pages/1_모바일_간편보기.py`: 스마트폰(~390px) 전용 세로 카드형 간편보기
- `.streamlit/config.toml`: White & Navy 라이트 테마
- `README_V3.md`: 본 안내 문서

## 적용 및 확인

1. 압축을 풀어 저장소 루트에 덮어쓰기(병합)한 뒤 `main` 브랜치에 푸시하면 Streamlit Community Cloud에 자동 반영됩니다.
2. **모바일 전용 주소**: 왼쪽 사이드바에서 `모바일 간편보기`를 누르거나, 배포 URL 뒤에 `/모바일_간편보기`를 붙여 스마트폰 홈 화면에 추가하면 앱처럼 열 수 있습니다.
3. 로컬 테스트:

```powershell
.\.venv\Scripts\streamlit.exe run src\dashboard.py
```

## 안내

- 교육·검증용 모니터링 도구이며 투자 자문이나 매매 권유가 아닙니다.
- `.env`, API 키, 계좌 잔고, 주문 실행 코드는 포함되어 있지 않습니다.
