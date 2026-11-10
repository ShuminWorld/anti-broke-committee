# 파산방지위원회 M0 아키텍처

Windows 11의 WSL2 Ubuntu에서 단일 Git 저장소와 Compose 프로젝트 `anti-broke-committee`를 사용한다.

| 경로 | 프로세스 | 책임 |
| --- | --- | --- |
| apps/web | web | Next.js·TypeScript 시작 화면과 웹 프로세스 상태 |
| services/api | api | FastAPI의 버전별 HTTP 계약, PostgreSQL 연결 검사, 스키마 마이그레이션 |
| services/worker | worker | 독립 프로세스의 기동 및 종료. 예약 작업은 후속 단계에서 등록 |
| compose.yaml | db | 비공개 PostgreSQL과 재기동 시 유지할 명명된 볼륨 |
| scripts | 검증 | 개발자가 반복 실행할 테스트와 통합 점검 |

웹과 API만 호스트 루프백으로 연결한다. API는 Compose 내부 DNS 이름 db로 접속한다. 브라우저에는 DB 자격 증명을 전달하지 않는다. 개발 비밀은 Git에서 제외한 .env로 공급한다. 웹 상태는 웹 프로세스 자체를, API 준비 상태는 실제 DB 쿼리 가능 여부를 나타낸다.

향후 계산 로직은 외부 I/O와 분리하고 수집·분석·알림은 worker 내부의 논리 모듈로 확장한다.

## M1 데이터 경계

API 이미지에 포함된 수집 CLI가 명시적 실행으로 공급원 CSV를 내려받고 PostgreSQL에 저장한다. worker의 예약 작업 등록은 스케줄러 선택 이후에 진행한다. 웹은 M0 시작 화면을 제공하며 M1 데이터 조회는 버전이 있는 API를 이용한다.

원본 응답과 수집 실행, 정규화 값과 수정 이력을 연결한다. 입력 검사는 DB와 독립적으로 실행하고 실행 결과는 성공·실패를 구별한다. 지표의 정의·주기·단위·출처는 카탈로그로 관리한다.

관측일은 발표 시각과 별개다. 최초 발표 시각을 확보하지 못한 CSV에는 발표 시각을 만들지 않고 실제 수집 시각 이후에만 이용 가능한 것으로 기록한다. API는 품질 상태 및 point-in-time 검증 여부를 제공한다.
