# M3 구현·검증 결과

2026-11-10 KST. WSL2 Ubuntu, 실제 Docker Engine·PostgreSQL과 Chromium에서 검증했다.

## 구현 범위

- /correlation의 Correlation Lab, 기존 대시보드 탐색 연결과 이코노믹 페이퍼 테마
- Python 순수 계산 모듈의 Pearson·평균 순위 Spearman, 완전한 월별 정렬, 이동 창과 달력 기준 시차
- 원본값·전월 차이·전월 변화율·과거/현재 기반 누적 표준화
- 엄격한 월말 이용가능 자료와 최신 수정본 회고 분석을 구별한 결과 및 품질 경고
- 비교 차트·산점도·이동 상관, 커서 가이드·관측점과 시차·입력값 표
- 입력 revision ID·출처 메타데이터·파라미터·알고리즘 버전·결과의 원자적 실행 이력 저장

새 런타임 의존성을 추가하지 않고 표준 라이브러리 계산과 기존 스택을 사용했다. API 알고리즘 버전은 m3-monthly-v1이다.

## 자동 검증

| 실행 | 결과 |
| --- | --- |
| sudo bash scripts/test-m1.sh | 58 passed, Ruff 검사·18개 파일 포맷 검사 통과 |
| 웹 npm test | 12개 통과 |
| 웹 lint·typecheck·production Docker build | 통과 |
| sudo bash scripts/test.sh | 네 서비스 기동·DB 중지/복구·유지 데이터·worker 재기동 회귀 통과 |
| scripts/test-m3-browser.cjs | 실제 엄격/회고 실행, 조건 변경·입력 거부·오류 재실행·모바일·커서 표시/해제 통과 |
| scripts/test-m2-browser.cjs | 기존 조회와 커서·모바일 회귀 통과 |
| git diff --check | 통과 |

수학 fixture 17개는 정확한 Pearson 기준값, 공식 문서 Spearman tie 예제, 상수열·부족 표본·누락 달, 시차 부호·달력 창, 월말 발표/이용가능 경계·개정본·일별 완전 집계·미래 입력 차단·0 분모와 극단값을 검증했다. API 검사는 격리된 실제 PostgreSQL에서 스키마·입력 제한·메타데이터·시점 제한·스냅샷·저장 실패 롤백을 포함한다.

## 실데이터 점검

scripts/test-m3-live.py를 개발 DB의 M1 수집 자료에 실행했다. 요청 구간은 2000-01-01부터 2026-11-10이다.

- 엄격 월말 모드의 전월 차이 — 0쌍, UNKNOWN, 계수 null. 과거 월말에 이용 가능했던 데이터가 없다는 결과다.
- 회고 모드의 전월 차이 — 320쌍, 2000-02~2026-09, Pearson 0.4369246044, Spearman 0.2352704329.
- 회고 모드의 원본값 321쌍, 전월 변화율·누적 표준화 각각 320쌍. 모든 계수는 유한하며 0시차 계수와 전체 계수가 일치했다.
- 모든 실제 분석은 point_in_time_verified=false를 유지했다. 결과는 탐색용 상관이며 인과관계·예측력의 검증을 뜻하지 않는다.
- 웹의 동일 출처 POST와 DB의 analysis_runs에 입력 수정본 10,122개 및 알고리즘 버전이 저장된 것을 직접 확인했다.

## 재현과 인계

```bash
docker compose up --build -d --wait
docker compose exec api alembic upgrade head
python3 scripts/test-m3-live.py
PLAYWRIGHT_MODULE=/tmp/abc-browser/node_modules/playwright node scripts/test-m3-browser.cjs
```

live/browser 검증은 M1 자료가 적재된 로컬 개발 환경을 전제로 한다. 브라우저 테스트는 별도로 설치한 Playwright·Chromium을 사용하며 프로젝트 의존성에 추가하지 않았다. API 주소는 ABC_API_URL, 웹 주소는 ABC_WEB_URL로 설정할 수 있다.

원시 로그는 /tmp/abc-m3-final-tests.log, /tmp/abc-m3-regression.log, /tmp/abc-m3-web-build.log에 있다. 시각 점검 화면은 /tmp/abc-m3-desktop.png와 /tmp/abc-m3-mobile.png다. 임시 파일 정리와 무관하게 이 문서에 검증 결과를 남긴다.

## 제약

현재 지표 두 개와 완전한 월별 비교를 대상으로 한다. 독립 표본 수·p-value·인과관계·예측 성능을 추정하지 않는다. 원천 vintage가 없어 엄격한 과거 시점 재현은 미검증이며 자료 부족은 판단 불가로 표시한다. 최소 표본 3쌍, 이동 창 12개월과 시차 ±6개월을 개발 기본값으로 선택했다.

GitHub 원격 푸시와 원격 CI 실행은 수행하지 않았다. M4 위험 탐지는 다음 마일스톤이다.
