# M2 구현과 검증

2026-11-10 KST. 기존 Next.js·FastAPI와 개발 PostgreSQL의 실제 데이터를 사용했다.

## 구현

- Overview에서 미국·한국 최신 관측값, 원천 출처, 관측일, 품질과 신선도를 제공한다.
- Market Explorer에서 국가·지표·날짜 범위 및 1년·5년·전체 프리셋을 선택한다.
- Canvas 차트는 결측 및 부재 구간을 연결하지 않고 터치·포인터로 원본값을 조회한다. 원본 소수 문자열은 표에서 보존한다.
- 1,000건씩 전체 페이지를 조회한다. 취소된 요청의 결과를 차단하고 중복·역순 페이지는 오류로 처리한다.
- 명시적인 읽기 전용 웹 중계가 내부 API로 연결한다. API 호스트와 DB 자격 증명은 브라우저로 보내지 않는다.
- 조회 기준일은 요청 시 UTC로 계산한다. 수집·발표·이용가능 시각은 KST로 표시한다.

## 검증

웹 테스트 9개, ESLint·TypeScript·프로덕션 빌드, 격리된 실제 PostgreSQL API 테스트 24개 및 Ruff 검사·포맷 검사가 통과했다. M0 전체 기동·장애 복구 회귀도 최종 구성에서 통과했다.

실제 Chromium에서 1440px·390px 뷰포트, 미국 전체 9,807건, 한국 지표 전환·표의 원본값·페이지 이동, 빈 기간·역전 날짜·503 후 재시도와 가로 넘침 부재를 확인했다.

시각 검증에서는 WSL에 한글 폰트가 없어 사각형으로 보인 문제를 찾아 검증 환경에 fonts-noto-cjk를 설치하고 재촬영했다. 최종 데스크톱·모바일 화면에서 한글을 확인했다. 외부 디자인 레퍼런스가 없으므로 수용 기준에 따라 직접 검토했다.

## 재현

```bash
sudo bash scripts/test-m1.sh
sudo bash scripts/test.sh
PLAYWRIGHT_MODULE=/tmp/abc-browser/node_modules/playwright node scripts/test-m2-browser.cjs
```

브라우저 테스트에는 별도 설치한 Playwright·Chromium과 M1 데이터가 적재된 실행 중인 개발 웹·API가 필요하다. 기본 주소는 http://127.0.0.1:3000이며 ABC_WEB_URL로 변경한다. 런타임 프로젝트 의존성은 추가하지 않았다. 브라우저 화면은 /tmp/abc-m2-desktop.png와 /tmp/abc-m2-mobile.png에 저장한다.

## 모바일 연결과 제약

Tailscale 1.104.5 공식 정적 배포의 SHA256을 확인하고 WSL systemd 서비스를 설치했다. 계정 연결 전 상태는 NeedsLogin이다. 사용자의 기기 등록과 휴대폰 Tailscale 연결이 필요하다. 인증 완료 전 비공개 HTTPS 주소와 실제 휴대폰 접속을 완료로 표시하지 않는다. 절차는 MOBILE_ACCESS.md에 기록했다.

마지막 숫자 관측일을 뜻하는 API latest_observation_date와 최신 관측의 결측 상태는 구별한다. 품질 PROVISIONAL과 시점 재현 미검증 정책은 유지한다. 전체 페이지는 데이터베이스의 고정 스냅샷을 제공하지 않으며 과거 분석 결과의 재현용 기능은 후속 설계 대상이다.

GitHub Actions 원격 실행·원격 푸시는 수행하지 않았다. M3 통계 분석은 별도 다음 단계다.
