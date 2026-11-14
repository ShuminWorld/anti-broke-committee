# M8 대표 금리와 수집 범위

2026-11-15 KST에 FRED 공식 CSV를 조회해 시계열 정의, 헤더, 첫 관측일, 마지막 관측일과 값을 대조했다. 미국 DFF와 한국 IRSTCI01KRM156N에 다음 세 지표를 추가했다. 모든 값은 비계절조정 금리(%)이며 단위가 같아도 거래 만기와 금리 결정 주체가 다르다.

| 경제권 | 시계열 · 공급원 | 관측 내용 | 전체 CSV 범위 · 행 수 | 마지막 값 |
| --- | --- | --- | --- | --- |
| 일본 JP | [IRSTCI01JPM156N · OECD via FRED](https://fred.stlouisfed.org/series/IRSTCI01JPM156N) | 24시간 미만 콜·은행간 금리, 월별 | 1985-07-01 ~ 2026-09-01 · 495 | 1.04300% |
| 중국 CN | [IR3TIB01CNM156N · OECD via FRED](https://fred.stlouisfed.org/series/IR3TIB01CNM156N) | 3개월(90일) 은행간 금리, 월별 | 1997-06-01 ~ 2026-08-01 · 351 | 1.4900% |
| 유로존 EA | [ECBDFR · ECB via FRED](https://fred.stlouisfed.org/series/ECBDFR) | 유로시스템의 익일물 예금금리, 주말 포함 일별 | 1999-01-01 ~ 2026-11-13 · 10,179 | 2.50% |

월별 지표의 날짜는 관측월의 1일이다. 실제 발표일은 별도로 검증되지 않아 `release_at`은 비어 있다. FRED의 표시 시간대는 America/Chicago이고, API는 실제 수집 시각과 사용 가능 시각을 함께 보존한다. 유로존 범위는 해당 시점의 회원국 구성이다. 중국 콜금리 대안의 마지막 관측월은 2025년 6월이라 최근 관측이 이어진 3개월물을 선택했다. [중국 콜금리 이력](https://fred.stlouisfed.org/data/IRSTCI01CNM156N)

수집기는 `https://fred.stlouisfed.org/graph/fredgraph.csv?id=<시계열 ID>`에서 원본을 내려받고 2000-01-01 이후 관측과 개정을 저장한다. 일별 시계열은 24시간마다, 월별 시계열은 72시간마다 갱신 여부를 확인한다. 신규 시계열도 기존 신선도 기준(일별 10일, 월별 100일)을 적용한다. 위 검증일 기준 중국은 106일 경과로 지연 상태다. 수집 성공 시각과 최신 관측일은 별개이며, 공급자가 새 값을 발표할 때까지 관측일·값을 유지한다.

보고서에서 원 제공기관, 시계열 ID, FRED 경유 사실과 기준 시각을 확인할 수 있다. OECD 시계열은 Main Economic Indicators의 각 시계열 설명에 지정된 인용과 권리 조건을 따른다. ECB 수치를 변환한 변화량은 포스터와 보고서에서 별도 항목으로 표시한다. [OECD 데이터 이용 조건](https://www.oecd.org/en/about/terms-conditions.html) · [ECB 저작권 안내](https://www.ecb.europa.eu/services/using-our-site/disclaimer/html/index.en.html) · [FRED 이용 조건](https://fred.stlouisfed.org/legal/)
