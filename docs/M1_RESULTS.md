# M1 구현·검증 결과

2026-11-10 KST, WSL2 Ubuntu의 실제 Docker Engine과 PostgreSQL에서 검증했다.

## 구현

FRED 공개 CSV 수동 수집, 지표 카탈로그, 원본 및 실행 이력, 정규화 관측값 개정 이력, Alembic 스키마, 기간·페이지 기반 읽기 API를 추가했다. 명세의 원본 문서는 보존했다.

## 실데이터

| 코드 | 관측값 수 | 실제 적재 구간 | 공식 페이지와 API의 대조값 |
| --- | --- | --- | --- |
| DFF | 9,807 | 2000-01-01–2026-11-06 | 2026-11-06 = 3.88 |
| IRSTCI01KRM156N | 321 | 2000-01-01–2026-09-01 | 2026-09-01 = 3.044 |

각 지표를 두 번 수집해 두 번째 실행의 changed=0을 확인했다. retained history 기준 결측 값과 부재 기간은 두 지표 모두 0이었다. 공식 출처는 DATA_SOURCES.md에 기록했다. 표의 대조는 선택한 기준점 검사이며 전체 관측값의 독립된 원천 기관 교차 검증은 수행하지 않았다. 품질은 PROVISIONAL을 유지한다.

## 자동 검증

- `sudo bash scripts/test-m1.sh` — 19 passed, Ruff 검사 및 11개 파일 포맷 검사 통과. 격리된 실제 PostgreSQL에서 수행했다.
- `sudo bash scripts/test.sh` — M0 회귀 통과. 웹 테스트·린트·타입 검사·프로덕션 빌드, 네 서비스 기동, DB 중지·복구와 데이터 유지, worker 재기동을 확인했다.
- 실제 개발 API의 두 기준점 응답이 공식 페이지와 일치함을 assert로 확인했다. release_at=null 및 point_in_time_verified=false도 확인했다.
- `git diff --check` — 통과.

실행 시 원시 로그 위치는 `/tmp/abc-m1-verified.log`, `/tmp/abc-m1-m0-regression.log`다. /tmp 로그는 OS 정리 대상이므로 이 문서에 결과를 남긴다.

## 제약과 다음 단계

수집은 명시적 CLI 실행으로 시작한다. 스케줄러, 공급원 확대, ECOS 직접 연결은 미결정 사항이다. 최초 발표 시각과 vintage가 없으므로 엄격한 point-in-time 재현은 검증되지 않았다. 신선도 기준은 개발 기본값이다.

DB 자체가 사용할 수 없는 동안에는 실패 실행을 DB에 남길 수 없으며 CLI가 원래 오류로 종료한다. 재실행으로 복구한다. ESLint 9의 upstream 지원 종료 경고가 있으며 현재 고정된 도구 조합의 검증은 통과했다.

GitHub Actions에 M1 검증 명령을 연결했다. 원격 푸시 및 원격 CI 실행은 수행하지 않았다. 다음 M2에서는 국가·지표·기간 선택과 차트·갱신 상태 화면을 구현한다.
