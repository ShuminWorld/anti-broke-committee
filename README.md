# 파산방지위원회 / Anti-Broke Committee

ABC는 개인용 거시경제 모니터링 프로젝트다. M0에서는 한국어 시작 화면, API·DB 연결 확인, 대기 상태의 worker를 실행할 수 있다.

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
