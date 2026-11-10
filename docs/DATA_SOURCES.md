# M1 공급원 조사

2026-11-10 KST에 공개 CSV 다운로드 응답과 공식 시계열 페이지를 확인했다.

| 코드 | 국가 | 원천 | 정의·주기 | 단위 | 시작 요청 |
| --- | --- | --- | --- | --- | --- |
| DFF | US | Federal Reserve Board, H.15 | 실효 연방기금금리, 일별 | Percent, NSA | 2000-01-01 |
| IRSTCI01KRM156N | KR | OECD, Main Economic Indicators | 24시간 미만 콜·은행간 금리, 월별 | Percent, NSA | 2000-01-01 |

공식 페이지와 첫 접근 결과의 기준값은 DFF 2026-11-06 = 3.88, 한국 2026-09-01 = 3.044다. 공급원이 개정할 수 있으므로 실행 시각과 원본을 함께 남긴다.

- [DFF 공식 정의](https://fred.stlouisfed.org/series/DFF)
- [한국 시계열 공식 정의와 OECD 출처 표기](https://fred.stlouisfed.org/series/IRSTCI01KRM156N)
- [공식 CSV 다운로드 안내](https://fred.stlouisfed.org/help/data/downloading/using-the-download-data-link/)
- [FRED 이용 조건](https://fred.stlouisfed.org/legal/)

개인 비상업적 사용과 출처 표기 조건으로 사용한다. 원천 저작권 고지를 유지하고 한국 자료에는 OECD 출처를 함께 기록한다. 공개 재배포나 상업 사용을 도입할 때는 원천 기관 조건을 재검토한다. HTML 스크래핑과 대량 탐색은 사용하지 않는다.

CSV는 각 관측치의 최초 발표 시각 및 vintage를 제공하지 않는다. 최신 수정본을 수집한 시각부터 이용 가능한 것으로 기록하며 엄격한 과거 시점 재현용 데이터로 취급하지 않는다. 빈 구간을 보간하지 않는다.

다운로드에 별도 키와 비용은 없었다. 무료 서비스의 가용성과 요청 한도는 보장되지 않으므로 수집은 순차·수동으로 시작하며 오류는 실패 실행으로 남긴다.
