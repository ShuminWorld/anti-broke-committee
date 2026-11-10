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

## M3 분석 경계

statistics_engine은 HTTP·DB와 분리된 순수 계산 모듈이다. analysis API가 Repeatable Read 트랜잭션에서 두 지표의 수정 이력을 읽고, 월별 시점 결합과 통계를 계산한 뒤 파라미터·메타데이터·입력 revision ID·결과를 analysis_runs에 함께 저장한다. 트랜잭션 실패 시 실행 결과를 부분 저장하지 않는다.

Next.js /correlation의 명시적 실행 버튼만 분석 POST를 보낸다. 서버 중계는 /api/v1/analysis/correlation만 허용하며 원본 내부 주소와 자격 증명을 클라이언트에 전달하지 않는다. GET 조회 계약은 기존대로 유지한다.

엄격한 월말 기준의 자료 가용성과 최신 수정본을 이용한 회고 분석을 결과 메타데이터로 구별한다. 비교는 현재 지원 지표의 완전한 월별 관측으로 제한한다.

## M4 위험 평가와 사건

웹의 /risks 화면은 GET /api/v1/risks로 마지막 저장 결과를 읽고 POST /api/v1/risks/evaluate로 현재 데이터를 평가한다. PostgreSQL의 평가 잠금으로 동시 쓰기를 직렬화한다. 평가 시점까지 공개되고 이용 가능한 수정본을 읽은 뒤 순수 규칙 엔진에 전달한다.

규칙 정의와 버전은 risk_rules, 실행 시각은 risk_runs, 근거와 각 실행의 상태 변화는 risk_evaluations에 저장한다. risk_events는 규칙 버전별 사건의 시작·최근 확인·최고 등급·해제를 추적한다. 부분 고유 인덱스는 규칙 버전당 열린 사건을 하나로 제한한다. 규칙·평가·사건 갱신은 같은 트랜잭션으로 처리한다.

## M5 역사적 검증

웹 /validation은 POST /api/v1/backtests로 한 번의 검증을 실행한다. GET /api/v1/backtests는 이력 목록을, GET /api/v1/backtests/{run_id}는 당시 저장한 조건과 결과를 반환한다. 웹에서 페이지를 열거나 이력을 선택하면 저장된 결과만 읽는다.

API는 Repeatable Read 트랜잭션에서 입력 수정본을 조회한다. 순수 계산 모듈 backtest_engine은 월말마다 필요한 자료를 선택해 M4 규칙을 호출하고 세 구간을 평가한다. backtest_runs에는 실행 시각, 알고리즘 버전, 규칙 정의, 파라미터, 신호·정답에 사용한 수정본 ID, 구간별 결과를 보관한다. 과거 검증 실행과 현재 운영 사건은 별도로 기록한다.

## M6 보고서와 발송

reports는 생성 시점의 지표·위험 평가와 최근 분석 요약을 하나의 문서로 저장한다. 보고서용 위험 평가는 순수 엔진을 호출하며 실행 시점의 자료 품질을 반영한다. /reports 화면은 보관된 문서를 표시한다. CSV·XLSX·JSON과 PNG·PDF는 같은 보고서 행을 사용한다.

worker가 KST 일일 예약과 Telegram 등록·발송을 실행한다. notification_deliveries는 날짜·사건·등급별 중복 방지와 다음 시도 시각을, notification_attempts는 개별 전송 결과를 기록한다. 전송 직전에 발송 중 상태를 먼저 저장하며 응답을 확정하지 못한 요청은 UNKNOWN으로 남긴다. API는 비밀값을 제외한 설정 상태와 발송 기록을 조회한다.
