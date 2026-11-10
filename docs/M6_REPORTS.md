# M6 보고서와 Telegram

## 범위와 수용 기준

현재 저장된 지표와 위험 평가, 최근 상관분석·백테스트의 요약을 보고서로 보관한다. 보고서 생성 시점의 데이터 기준일, UTC·KST 시각, 원천 출처, 지표 품질, 규칙·알고리즘 버전과 분석 실행 ID를 함께 제공한다. 기록한 보고서는 나중에 조회해도 당시 결과를 유지한다.

CSV·XLSX·JSON은 서버에서, PNG·PDF는 브라우저에서 저장된 보고서 내용으로 생성한다. 이미지가 여러 페이지에 걸치면 PNG를 페이지별로, PDF를 하나의 다중 페이지 파일로 제공한다. 한국어와 숫자를 읽을 수 있어야 하며 데이터 누락 없이 모든 보고서 행을 출력한다.

PDF는 이미지 기반 A4 문서다. 텍스트 검색·복사나 수치 재사용에는 CSV·XLSX·JSON을 사용할 수 있다.

## 일일 보고와 위험 알림

일일 보고는 Asia/Seoul 기준 하루 한 번을 기본으로 한다. 발송 시각은 변경 가능한 개발 기본값 07:30이다. 대상은 환경 설정에 등록한 본인 개인 Chat ID 하나이며 해당 대화에서 /start를 받은 뒤 등록한다. 토큰과 Chat ID를 로그나 브라우저로 전달하지 않는다.

실험 규칙은 일일 보고서에 실험 상태로 표시한다. 추가 위험 알림은 검증된 WARNING·CRITICAL 등급, 발송 가능 상태, 입력 품질과 신선도를 모두 통과한 사건에 한한다. 같은 사건의 같은 등급을 반복 발송하지 않고, 등급 상승과 해제를 이력에서 구분한다. 데이터가 부족하면 UNKNOWN과 사유를 표시한다.

## 실패와 중복 처리

예약 키와 발송 기록을 PostgreSQL에 저장해 재기동과 동시 실행을 견딘다. 속도 제한에는 서버가 제공한 재시도 시간을 적용한다. 전송 결과를 확인하지 못한 요청은 별도 상태로 남겨 중복 위험을 드러낸다.

Telegram Bot API sendMessage에는 사용자가 지정하는 중복 방지 키가 없다. 따라서 전송 이후 응답이 유실된 경우 완전한 단 한 번 전달을 보장할 수 없다. API 계약과 호출 제한은 공식 문서에서 확인했다. [sendMessage](https://core.telegram.org/bots/api#sendmessage), [getUpdates](https://core.telegram.org/bots/api#getupdates), [호출 제한](https://core.telegram.org/bots/faq#how-do-i-avoid-hitting-limits)

## 검증 계획

- 저장된 시점과 근거 유지, 결측·지연·잘못된 데이터, 다중 페이지 출력과 스프레드시트 수식 주입을 검사한다.
- Telegram 호출을 모의하여 수신자 제한, /start 등록, 같은 날짜·사건 중복 방지, 등급 상승, 429·실패·응답 유실·동시 실행을 검사한다.
- 데스크톱·모바일에서 보고서 생성·이력 조회·다섯 형식 다운로드를 확인한다.
- 실발송 검증에는 사용자의 로컬 봇 설정과 개인 대화 등록이 필요하다.

## Telegram 설정

프로젝트의 로컬 `.env`에 봇 토큰과 본인의 개인 Chat ID를 설정한다. 실제 값은 Git에 포함하지 않는다.

```dotenv
TELEGRAM_ENABLED=true
TELEGRAM_BOT_TOKEN=<본인 봇 토큰>
TELEGRAM_ALLOWED_CHAT_ID=<본인 개인 Chat ID>
TELEGRAM_DAILY_TIME=07:30
ABC_DASHBOARD_URL=<휴대폰에서 접근 가능한 비공개 대시보드 주소>
TELEGRAM_RISK_COOLDOWN_SECONDS=3600
TELEGRAM_RISK_MAX_AGE_SECONDS=900
```

설정을 반영하려면 `docker compose up -d api worker`를 실행한다. Telegram에서 해당 봇에 /start를 보내고 보고서 화면에서 등록 상태를 확인한다. 일일 발송 시각이 이미 지난 경우 worker의 다음 처리 주기에 당일 보고서를 발송한다. 휴대폰에서 보고서 링크를 열려면 ABC_DASHBOARD_URL에 Tailscale 등으로 접근 가능한 주소를 지정한다.

위험 알림의 개발 기본값은 사건별 1시간 간격과 최근 15분 이내 위험 평가다. 재시도·발송 직전에 최신 관측 수정본과 품질을 다시 확인한다. 설정을 활성화하면 worker가 주기적으로 Telegram API에 접속하므로 토큰과 수신자 설정을 완료한 뒤 활성화한다.

worker는 30초마다 확인하며 한 주기에 최대 한 건을 전송한다. 실패 재시도는 최대 5번의 전송 시도 안에서 지수 간격과 서버의 재시도 시간을 따른다. 설정된 봇 또는 수신자가 바뀌면 등록을 다시 확인한다.

UNKNOWN 상태의 메시지는 수신 대화에서 도착 여부를 확인한 뒤 복구한다. GET /api/v1/notifications의 발송 ID를 사용해 `docker compose exec worker python -m abc_api.notification_admin <발송ID> --confirm-not-delivered`를 실행하면 재시도 대기열에 넣는다. 다음 실행 주기에 최신 자격 조건을 다시 검사한다. 수신 여부를 확인할 수 없다면 UNKNOWN 상태를 유지한다.

## 검증 결과 (2026-11-11)

API·DB 테스트 140개와 웹 테스트 18개, Ruff·ESLint·타입 검사·프로덕션 빌드가 통과했다. 격리된 DB와 모의 Telegram에서 개인 대화 등록, 동시 실행 4건, 일일 중복 방지, 429 대기와 최대 재시도, 등급 상승·쿨다운·UNKNOWN·해제에 따른 취소, 전송 중 재시작을 확인했다. Compose DB 복구·데이터 보존과 worker 정상 종료·재기동도 통과했다.

실제 저장 자료의 보고서 300행을 CSV·XLSX·JSON과 대조했고 모든 행이 보존됐다. 브라우저에서 PNG 10개와 10페이지 A4 PDF를 내려받아 PDF 파서와 페이지 이미지로 확인했다. PDF는 이미지 기반이며 텍스트 검색용 자료는 별도 형식으로 제공한다.

현재 로컬 환경에는 봇 토큰과 수신자 설정이 없어 실제 Telegram 수신은 미검증이다. 자격 증명 없이 수행한 검사는 모의 전송까지다.
