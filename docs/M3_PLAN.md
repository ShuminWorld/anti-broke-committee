# M3 통계 비교와 Correlation Lab

## 범위와 수용 기준

- 현재 미국·한국 두 지표의 월별 비교, Pearson·Spearman, 이동 상관관계, -12~12개월 시차 탐색과 산점도를 제공한다.
- 원본값, 전월 차이, 전월 변화율, 표준화 표시를 선택한다. 금리 전월 차이의 단위는 퍼센트포인트다.
- 기본 분석은 available_at 기준 엄격한 월말 시점 결합이다. 현재 데이터에 vintage가 없어 엄격 모드에서 표본이 없을 수 있으며 판단 불가를 표시한다.
- 사용자가 회고 분석을 선택하면 최신 수정본을 관측 월에 맞춘다. 당시 이용가능 정보를 재현한 결과로 표시하지 않는다.
- 일별 자료는 완전한 달의 일별 값 산술평균, 월별 자료는 해당 월 값으로 정렬한다. 달력상의 빈 기간·결측을 채우지 않는다.
- 양의 시차 k는 X(t)와 Y(t+k)를 비교한다. 월별 결측을 건너뛰어 인덱스만 이동시키지 않는다.
- 최소 3개 쌍, 상수열·0으로 나눔·부족한 표본·결측과 tie rank를 검증한다. 유효하지 않은 상관계수는 null과 사유를 반환한다.
- 표본 수는 관측 쌍의 수다. 독립 표본 수로 단정하지 않으며 작은 표본과 원본 수준의 허위 상관·다중 시차 탐색 위험을 표시한다.
- 분석 요청·입력 revision ID·알고리즘 버전·결과를 저장해 입력 근거를 추적한다.
- 외부 네트워크 없는 수학 fixture, 실제 PostgreSQL API 검사와 데스크톱·모바일 UI를 검증한다.

## API 계약

POST /api/v1/analysis/correlation. 입력은 x_id, y_id, start, end, mode(strict/retrospective), transform(level/difference/pct_change/zscore), window(3~60, 기본12), max_lag(0~12, 기본6)이다. 시작일은 2000-01-01 이후, 종료일은 오늘 이하다. 서로 다른 지표를 선택한다.

결과는 run_id, algorithm_version, parameters, x_indicator, y_indicator, status(OK/UNKNOWN), reason, point_in_time_verified, sample_count, used_start, used_end, pearson, spearman, pairs, rolling, lags, warnings, input_revision_ids를 포함한다.

pairs는 month(YYYY-MM-01), x, y. rolling은 month, n, pearson, spearman, reason. lags는 lag, n, pearson, spearman, reason. 상관 결과는 유한한 숫자 또는 null이다. 엄격 모드도 사용한 모든 입력에 point_in_time_verified가 참일 때만 재현 검증 완료로 표시한다. 실패·표본 부족도 분석 실행 결과로 기록한다.

## UI와 경계

기존 이코노믹 페이퍼 테마의 /correlation 페이지로 제공한다. 지표 두 개·기간·분석 모드·변환·이동 창·시차 범위를 선택하고 명시적 분석 실행 버튼으로 요청한다. 결과 표본 수·사용 구간·출처·품질 경고를 노출한다. 비교 시계열·산점도·이동 상관과 시차 표를 제공한다. 정상 데이터와 UNKNOWN을 구별한다.

M4 위험 탐지로 확장하지 않는다. 초기 구현은 표준 라이브러리 수학 계산으로 진행하며 새 런타임 의존성을 추가하지 않는다.
