# 파산방지위원회 / Anti-Broke Committee

ABC는 개인용 거시경제 모니터링 프로젝트다. [대시보드](http://localhost:3000)에서 미국·한국·일본·중국·유로존의 대표 금리, 주요 시장 지수와 금 시세를 관측일·단위·출처와 함께 조회한다.

## M8 다섯 경제권과 시범 운영

시장 지표 확장에서는 미국 10년물 국채 수익률, 코스피·나스닥 종합지수와 국제 금 현물 환산가를 제공한다. 차트와 브리핑의 단위는 지표별로 표시한다. 국채 수익률의 변화는 퍼센트포인트, 주가지수의 변화는 포인트, 금 환산가의 변화는 원/g으로 읽는다. 금은 공급원의 원화 표시 트로이온스 가격을 31.1034768g으로 나누며 수집일부터 이력을 쌓는다. 공급원과 이력 범위는 [시장 자료 안내](docs/MARKET_DATA.md)를 따른다.

일본 콜·은행간 금리, 중국 3개월 은행간 금리, 유로존 ECB 예금금리를 추가했다. 경제권별로 금리의 만기, 결정 방식, 관측 주기가 다르므로 차트와 브리핑에서 지표 정의·출처·최신성을 함께 확인한다. 위험 규칙과 역사적 사건 검증은 미국·한국 범위로 표시한다. [지표 선정과 원천 자료](docs/M8_SOURCES.md)

worker가 새 지표를 자동 수집한다. 즉시 재수집하려면 호스트에서 `bash scripts/run-job.sh collect:<지표코드>`를 실행한다. 로컬 설치에서 `python3 scripts/test-m8-live.py`는 실제 지표로 회고 분석과 보고서를 한 건씩 저장하고, CSV·XLSX·JSON 및 공유용 포스터를 검사한다.

시범 운영 결과는 `docker compose exec -T api python - < scripts/pilot-status.py`로 조회한다. [시범 운영 기간과 평가 방법](docs/M8_PILOT.md)

M1에서는 미국·한국 대표 지표의 수동 수집, 원본·수정 이력 저장 및 읽기 API를 제공한다. [공급원 조사](docs/DATA_SOURCES.md)와 [M1 수용 기준](docs/M1_PLAN.md)에 선택 근거를 기록했다.

## M6 보고서와 Telegram

Telegram 일일 브리핑은 핵심 지표와 위험 등급을 한 장의 포스터로 전송한다. 받은 사진을 원하는 대화로 전달할 수 있고, 보고서 화면에서도 같은 PNG를 저장할 수 있다.

[보고서](http://localhost:3000/reports)에서 현재 자료로 보고서를 만들고 저장된 이력을 조회한다. CSV·XLSX·JSON으로 내려받거나 이미지·PDF를 준비해 PNG 페이지와 다중 페이지 PDF를 저장할 수 있다. 데이터 기준 시각, 출처와 품질, 최근 분석 실행 정보가 포함된다.

Telegram 설정과 검증 범위는 [M6 보고서 안내](docs/M6_REPORTS.md)를 따른다. 업데이트 후 `docker compose up --build -d --wait`와 `docker compose exec api alembic upgrade head`로 서비스와 DB 스키마를 적용한다.

## M5 역사적 검증

[역사적 검증](http://localhost:3000/validation)에서 위험 규칙과 기간을 선택해 백테스트를 실행한다. 각 월말 신호와 다음 3개월의 한국 금리 급등 사건을 대조하고, 시간순 세 구간별 적중·오경보·미탐과 기준 예측을 비교한다. 실행한 조건과 결과는 이력에서 다시 열 수 있다.

기존 설치는 `docker compose up --build -d --wait` 후 `docker compose exec api alembic upgrade head`를 실행한다. 엄격 모드에서는 과거 시점에 사용 가능했던 자료가 부족해 성능 지표가 비어 있을 수 있다. 정의와 해석은 [M5 역사적 검증 방법](docs/M5_VALIDATION.md)을 참고한다.

## M4 위험 모니터

[위험 모니터](http://localhost:3000/risks)에서 마지막 평가를 조회하고 새 평가를 실행할 수 있다. 미국 금리 수준과 한국 금리의 연속 상승, 두 조건의 동시 충족을 점검한다. 등급과 함께 데이터 품질, 판정 근거, 사건의 발생·유지·해제를 확인한다.

기존 설치는 아래 Compose 업데이트 및 마이그레이션 명령을 먼저 실행한다. 실험용 임계값과 검증 절차는 [M4 위험 규칙과 수용 기준](docs/M4_RISK_MONITOR.md)에 기록했다.

## M3 Correlation Lab

[상관관계 분석](http://localhost:3000/correlation)에서 두 지표, 기간, 데이터 결합 방식과 변환을 선택한 뒤 분석 실행을 누른다. Pearson·Spearman, 월별 비교·산점도·이동 상관과 시차별 표본 수를 제공한다. 기존 차트처럼 커서로 관측값을 확인할 수 있다.

기본값은 엄격한 월말 이용가능 자료 결합과 전월 차이다. 현재 M1의 최초 수집 시각으로 과거 월말 데이터를 재현할 수 없어 기본 분석은 판정 불가가 될 수 있다. 최신 수정본의 관측 월을 비교하려면 회고 분석을 명시적으로 선택한다. 계산된 상관관계는 인과관계나 미래 예측을 입증하지 않는다.

업데이트 후 API 스키마를 적용한다.

```bash
docker compose up --build -d --wait
docker compose exec api alembic upgrade head
```

[분석 방법과 시간 정합성](docs/M3_METHODS.md), [수용 기준](docs/M3_PLAN.md)와 [검증 결과](docs/M3_RESULTS.md)를 확인한다. 분석 실행은 analysis_runs에 파라미터·입력 수정본 ID·알고리즘 버전·결과를 저장한다.

## M2 대시보드와 모바일 접근

웹 시작 주소에서 Overview와 Market Explorer를 제공한다. 미국·한국 지표와 날짜 범위를 선택해 차트 및 원본값을 조회한다. 같은 출처의 읽기 API 중계를 사용하므로 브라우저에서 별도의 API 호스트 설정이 필요하지 않다.

Compose 웹 컨테이너는 API_INTERNAL_URL=http://api:8000을 사용한다. 로컬 npm run dev는 기본값 http://127.0.0.1:8000을 사용한다. 이 변수는 서버 전용이다.

모바일 접속은 [비공개 연결 안내](docs/MOBILE_ACCESS.md)를 따른다. Tailscale 계정 인증 및 휴대폰 연결이 필요하다. [M2 수용 기준](docs/M2_PLAN.md)과 [검증 시나리오](docs/M2_TEST_CASES.md)를 참고한다.

## M1 수집과 조회

기동한 API 컨테이너에서 마이그레이션을 적용한 뒤 명시적으로 수집한다.

```bash
docker compose up --build -d --wait
docker compose exec api alembic upgrade head
docker compose exec api python -m abc_api.ingest all
curl -fsS http://127.0.0.1:8000/api/v1/indicators
curl -fsS 'http://127.0.0.1:8000/api/v1/series/DFF?start=2026-01-01&limit=100'
curl -fsS 'http://127.0.0.1:8000/api/v1/series/IRSTCI01KRM156N?limit=100&offset=0'
```

대상 코드는 DFF(미국 일별 실효 연방기금금리)와 IRSTCI01KRM156N(한국 월별 콜·은행간 금리)이다. `all` 대신 코드 하나를 지정할 수 있다. 같은 입력을 다시 수집하면 변경된 관측값만 새 수정본으로 저장한다. 원본 응답과 실행은 매번 기록한다.

읽기 API는 기간과 limit·offset으로 페이지를 나누고 금리 숫자를 문자열로 반환해 소수 정밀도를 보존한다. 품질 PROVISIONAL과 결측 MISSING, 신선도, 원천 출처 및 시각을 함께 확인한다. 발표 시각과 historical vintage를 확보하지 못한 값은 `point_in_time_verified=false`로 제공한다. 수집한 최신 수정본으로 엄격한 과거 시점 재현을 주장할 수 없다.

신선도의 초기 허용 지연은 DFF 10일, 한국 월별 지표 100일로 선택한 개발 기본값이다. 공식 공급원의 SLA가 아니며 `services/api/abc_api/catalog.py`에서 관리한다. 최신성만으로 검증 완료 상태를 부여하지 않는다.

M1의 네트워크 없는 PostgreSQL 통합 검증은 `sudo bash scripts/test-m1.sh`로 실행한다. 전용 DB에서 동시 수집, 중복 방지, 개정 이력, 저장 중 실패의 롤백, 입력·오류 응답 및 신선도 판정을 확인한다. 실제 공급원 접근은 위 수집 명령으로 별도 검증한다.

## WSL2에서 실행

Ubuntu의 프로젝트 루트 `~/workspace/anti-broke-committee`에서 실행한다. Docker Engine, Compose v2, Buildx, OpenSSL이 필요하다. 현재 계정에 Docker 소켓 접근 권한이 없으면 Docker 명령 앞에 `sudo`를 붙인다.

```bash
# 최초 한 번만 실행한다. 기존 .env는 보존한다.
if [ ! -e .env ]; then
  (umask 077 && sed "s/^POSTGRES_PASSWORD=$/POSTGRES_PASSWORD=$(openssl rand -hex 32)/" .env.example > .env)
fi
docker compose up --build -d --wait
docker compose ps
curl -fsS http://127.0.0.1:3000/health
curl -fsS http://127.0.0.1:8000/api/v1/health
```

[시작 화면](http://127.0.0.1:3000)은 웹 서비스의 이름을 표시한다. 웹 상태 응답은 `{"service":"web","status":"ok"}`, API 준비 응답은 `{"status":"ok","database":"up"}`이다. API가 DB 조회에 실패하면 HTTP 503과 `{"status":"unavailable","database":"down"}`을 반환한다. API의 `/health`도 같은 계약을 제공한다.

`WEB_PORT`와 `API_PORT`로 호스트 포트를 바꿀 수 있다. DB에는 내부 네트워크를 통해 접속하며 데이터는 명명된 볼륨에 저장한다. 생성된 DB의 인증 정보는 볼륨 초기화 시 적용되므로 기존 볼륨에서 비밀번호를 바꿀 때는 PostgreSQL 계정도 함께 갱신한다.

```bash
docker compose exec api alembic upgrade head
docker compose logs --tail 50
docker compose down
```

M0에는 도메인 마이그레이션이 없다. Alembic 설정과 리비전 디렉터리는 `services/api/migrations`에 준비되어 있다. 코드를 수정한 뒤 `docker compose up --build -d --wait`를 다시 실행한다.

## M7 운영

[운영 대시보드](http://localhost:3000/operations)에서 작업별 최근 성공·실패 시각, 지표 관측 지연과 백업 검증 결과를 조회한다. 기존 설치는 API와 worker를 갱신하기 전에 마이그레이션을 적용한다.

```bash
docker compose build
docker compose run --rm --no-deps api alembic upgrade head
docker compose up -d --wait
```

worker는 마지막 수집 기록을 기준으로 미국 일별 지표를 24시간마다, 한국 월별 지표를 72시간마다 확인한다. 이는 공급원의 새 발표·개정 확인 간격이며, 저장되는 관측값은 각각 일별·월별이다. 수집 실패는 한 시간 뒤 다시 시도한다. 위험 규칙은 10분마다 별도로 평가한다. 개발 환경에서 자동 수집과 정기 위험 평가를 끄려면 `.env`에 `ABC_COLLECTION_ENABLED=false`를 지정한다.

관리자는 WSL 프로젝트 루트에서 `bash scripts/run-job.sh collect:DFF` 또는 `bash scripts/run-job.sh collect:IRSTCI01KRM156N`으로 즉시 재수집할 수 있다. 백업 타이머 설치 및 복제 위치 설정은 [백업·복원 안내](docs/M7_BACKUP.md), 장애 재현과 비공개 접근 검증은 [운영 복구 안내](docs/M7_RECOVERY.md)를 따른다.

## 자동 검증

```bash
bash scripts/test.sh
```

Docker 소켓에 관리자 권한이 필요한 환경에서는 `sudo bash scripts/test.sh`를 사용한다. Linux/WSL의 Bash, Python 3, curl, OpenSSL을 사용한다. 최초 빌드에는 레지스트리 접근이 필요하다. 테스트는 전용 Compose 프로젝트와 임의 포트를 만들고 종료 시 전용 볼륨을 삭제한다. 같은 명령을 GitHub Actions에서 실행한다.

| 대상 | 검증 내용 |
| --- | --- |
| 웹 | 헬스 핸들러 단위 테스트, ESLint, TypeScript, Next.js 프로덕션 빌드와 실제 HTTP 응답 |
| API | Ruff 검사, 격리된 pytest, 실제 PostgreSQL 연결 및 Alembic 실행 |
| 장애·복구 | DB 정지 시 503, 재기동 시 200과 저장값 유지, worker 정상 종료·재기동 |

로컬에서 빠르게 반복하려면 `apps/web`에서 Node 24로 `npm ci && npm test && npm run lint && npm run typecheck`, `services/api`에서 `uv sync --locked && uv run --locked pytest && uv run --locked ruff check .`를 실행한다.

## 설계 및 인수 기준

- [아키텍처와 디렉터리 책임](docs/ARCHITECTURE.md)
- [M0 요구사항과 수용 기준](docs/REQUIREMENTS.md)
- [마일스톤과 진입 조건](docs/ROADMAP.md)
- [미결정 사항](docs/OPEN_DECISIONS.md)
- [통합 명세 v1.1](docs/ABC_Integrated_Spec_v1.1.md) · [개발 지침 v1.1](docs/ABC_Codex_Master_Prompt_v1.1.md)
