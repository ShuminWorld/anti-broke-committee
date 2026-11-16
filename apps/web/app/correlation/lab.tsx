"use client";

import Link from "next/link";
import Term from "../term";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { names, type Indicator } from "../data";
import AnalysisPlot from "./plots";
import {
  coefficient,
  transformNames,
  units,
  validateParameters,
  type Analysis,
  type Parameters,
} from "./data";

const fallbackIndicators = [
  { id: "DFF", name: names.DFF },
  { id: "IRSTCI01KRM156N", name: names.IRSTCI01KRM156N },
];
const reasons: Record<string, string> = {
  INSUFFICIENT_PAIRS: "유효한 관측 쌍이 3개 미만입니다.",
  CONSTANT_SERIES: "값이 일정한 지표가 있어 상관계수를 계산할 수 없습니다.",
  NON_FINITE_RESULT: "유효한 상관계수를 계산할 수 없습니다.",
  INCOMPLETE_WINDOW: "이동 창의 모든 달에 유효한 관측 쌍이 필요합니다.",
};

export default function CorrelationLab({ today }: { today: string }) {
  const [parameters, setParameters] = useState<Parameters>({
    x_id: "DFF",
    y_id: "IRSTCI01KRM156N",
    start: "2000-01-01",
    end: today,
    mode: "strict",
    transform: "difference",
    window: 12,
    max_lag: 6,
  });
  const [catalog, setCatalog] = useState<Indicator[]>([]);
  const [result, setResult] = useState<Analysis | null>(null);
  const [submitted, setSubmitted] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [tablePage, setTablePage] = useState(0);
  const controller = useRef<AbortController | null>(null);
  const dirty = result !== null && submitted !== JSON.stringify(parameters);
  const invalid = validateParameters(parameters, today);
  const options = catalog.length ? catalog : fallbackIndicators;

  useEffect(() => {
    const cancellation = new AbortController();
    fetch("/api/v1/indicators", {
      signal: cancellation.signal,
      cache: "no-store",
    })
      .then((response) => {
        if (!response.ok) throw new Error("catalog");
        return response.json();
      })
      .then((data) => {
        if (!cancellation.signal.aborted) setCatalog(data.items);
      })
      .catch(() => {});
    return () => {
      cancellation.abort();
      controller.current?.abort();
    };
  }, []);

  function update<K extends keyof Parameters>(key: K, value: Parameters[K]) {
    controller.current?.abort();
    setLoading(false);
    setError("");
    setParameters((previous) => ({ ...previous, [key]: value }));
  }

  async function analyze(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (invalid) {
      setError(invalid);
      return;
    }
    controller.current?.abort();
    const cancellation = new AbortController();
    controller.current = cancellation;
    setResult(null);
    setError("");
    setLoading(true);
    setTablePage(0);
    const requestKey = JSON.stringify(parameters);
    try {
      const response = await fetch("/api/v1/analysis/correlation", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: requestKey,
        signal: cancellation.signal,
        cache: "no-store",
      });
      if (!response.ok) {
        throw new Error(
          response.status === 422
            ? "분석 조건을 확인해 주세요."
            : "분석 서비스에 연결할 수 없습니다. 잠시 후 다시 실행해 주세요.",
        );
      }
      const analysis = (await response.json()) as Analysis;
      if (
        !Array.isArray(analysis.pairs) ||
        !Array.isArray(analysis.rolling) ||
        !Array.isArray(analysis.lags) ||
        !["OK", "UNKNOWN"].includes(analysis.status)
      )
        throw new Error("분석 응답 형식을 확인할 수 없습니다.");
      if (!cancellation.signal.aborted) {
        setResult(analysis);
        setSubmitted(requestKey);
      }
    } catch (failure) {
      if (!cancellation.signal.aborted)
        setError(
          failure instanceof Error ? failure.message : "분석에 실패했습니다.",
        );
    } finally {
      if (!cancellation.signal.aborted) setLoading(false);
    }
  }

  const used = result?.parameters;
  const xName = result
    ? names[result.x_indicator.id] || result.x_indicator.name
    : "";
  const yName = result
    ? names[result.y_indicator.id] || result.y_indicator.name
    : "";
  const unit = used ? units[used.transform] : "";
  const displayedPairs =
    result?.pairs.slice(tablePage * 12, tablePage * 12 + 12) || [];

  return (
    <main className="lab-page">
      <header className="masthead">
        <Link href="/" className="brand">
          <span>
            파산방지위원회<small>Anti-Broke Committee</small>
          </span>
        </Link>
        <nav aria-label="주요 메뉴">
          <Link href="/">시장 개요</Link>
          <Link href="/#explorer">지표 탐색</Link>
          <Link href="/correlation" aria-current="page">
            상관관계 분석
          </Link>
          <Link href="/risks">위험 모니터</Link>
          <Link href="/validation">역사적 검증</Link>
          <Link href="/reports">보고서</Link><Link href="/operations">운영</Link><Link href="/glossary">용어사전</Link>
        </nav>
      </header>
      <section className="lab-intro" aria-labelledby="lab-title">
        <p className="eyebrow">CORRELATION LAB</p>
        <h1 id="lab-title">지표 사이의 관계</h1>
        <p className="intro">
            같은 월의 관측값으로 지표의 흐름을 비교합니다. 상관관계와 시차는
          인과관계나 미래 예측의 근거가 아닙니다.
        </p>
      </section>
      <form onSubmit={analyze} className="lab-form" aria-label="통계 비교 조건">
        <div className="filters lab-filters">
          <label>
            지표 X
            <select
              aria-label="지표 X"
              value={parameters.x_id}
              onChange={(event) => update("x_id", event.target.value)}
            >
              {options.map((indicator) => (
                <option key={indicator.id} value={indicator.id}>
                  {names[indicator.id] || indicator.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            지표 Y
            <select
              aria-label="지표 Y"
              value={parameters.y_id}
              onChange={(event) => update("y_id", event.target.value)}
            >
              {options.map((indicator) => (
                <option key={indicator.id} value={indicator.id}>
                  {names[indicator.id] || indicator.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            분석 시작일
            <input
              aria-label="분석 시작일"
              type="date"
              required
              min="2000-01-01"
              max={today}
              value={parameters.start}
              onChange={(event) => update("start", event.target.value)}
            />
          </label>
          <label>
            분석 종료일
            <input
              aria-label="분석 종료일"
              type="date"
              required
              min="2000-01-01"
              max={today}
              value={parameters.end}
              onChange={(event) => update("end", event.target.value)}
            />
          </label>
          <label>
            <Term term={parameters.mode}>데이터 결합</Term>
            <select
              aria-label="데이터 결합"
              value={parameters.mode}
              onChange={(event) =>
                update("mode", event.target.value as Parameters["mode"])
              }
            >
              <option value="strict">엄격한 월말 시점</option>
              <option value="retrospective">회고 분석 · 최신 수정본</option>
            </select>
          </label>
          <label>
            <Term term={parameters.transform}>값의 변환</Term>
            <select
              aria-label="값의 변환"
              value={parameters.transform}
              onChange={(event) =>
                update(
                  "transform",
                  event.target.value as Parameters["transform"],
                )
              }
            >
              {Object.entries(transformNames).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label>
            <Term term="이동 창">이동 창 (개월)</Term>
            <input
              aria-label="이동 창 (개월)"
              type="number"
              required
              min="3"
              max="60"
              step="1"
              value={parameters.window}
              onChange={(event) => update("window", Number(event.target.value))}
            />
          </label>
          <label>
            <Term term="시차">시차 범위 (±개월)</Term>
            <input
              aria-label="시차 범위 (±개월)"
              type="number"
              required
              min="0"
              max="12"
              step="1"
              value={parameters.max_lag}
              onChange={(event) =>
                update("max_lag", Number(event.target.value))
              }
            />
          </label>
        </div>
        <p className="lab-method">
          {parameters.mode === "strict"
            ? "각 월말까지 이용 가능했던 자료만 사용합니다. 현재 저장된 자료에 과거 발표본이 없어 유효한 쌍이 없을 수 있습니다."
            : "최신 수정본을 관측 월에 맞춥니다. 당시 이용 가능했던 정보를 재현한 결과로 사용할 수 없습니다."}
        </p>
        <p className="lab-method">
          일별 자료는 누락 없는 한 달의 산술평균, 월별 자료는 해당 월 값으로
          결합합니다. 부분 월과 결측은 제외합니다. 누적 표준화는 해당 월까지의
          평균과 표본 표준편차를 사용합니다.
        </p>
        <div className="lab-submit">
          <button type="submit" disabled={loading || Boolean(invalid)}>
            {loading ? "분석 중…" : "분석 실행"}
          </button>
          <span>{invalid || "조건을 선택한 뒤 실행하세요."}</span>
        </div>
      </form>
        {catalog.some(item => [parameters.x_id, parameters.y_id].includes(item.id) &&
          (item.calendar === "business" || item.price_basis === "source_snapshot")) && (
          <p className="notice">
            거래일 자료는 휴장일 때문에 월별 분석의 완전한 날짜 조건을 충족하지 못할 수 있습니다.
            금 현물 환산가는 첫 수집 이후 자료를 쌓으므로, 충분한 관측이 모일 때까지 판정 불가로 표시될 수 있습니다.
          </p>
        )}
      {loading && (
        <p className="notice" role="status">
          월별 정렬과 통계 계산을 진행하고 있습니다…
        </p>
      )}
      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}
      {result && (
        <section
          className="lab-results"
          aria-label="통계 비교 결과"
          aria-live="polite"
        >
          {dirty && (
            <p className="lab-dirty" role="status">
              입력 조건이 변경되었습니다. 아래는 이전 실행 결과입니다. 새 조건은
              분석 실행 후 반영됩니다.
            </p>
          )}
          <div className="section-heading compact">
            <div>
              <p className="eyebrow">
                {used?.mode === "retrospective"
                  ? "RETROSPECTIVE · 최신 수정본 회고 분석"
                  : "MONTH-END · 월말 이용가능 자료"}
              </p>
              <h2>
                {xName} × {yName}
              </h2>
            </div>
            <span className="status">
              {result.point_in_time_verified
                ? "시점 재현 검증됨"
                : "시점 재현 미검증"}
            </span>
          </div>
          <p className="lab-executed">
            실행 #{result.run_id} · {result.algorithm_version} ·{" "}
            {used && transformNames[used.transform]} ({unit}) · 이동 창{" "}
            {used?.window}개월 · 시차 ±{used?.max_lag}개월
          </p>
          {result.status === "UNKNOWN" && (
            <p className="notice" role="status">
              판정 불가 ·{" "}
              {result.reason
                ? reasons[result.reason] || result.reason
                : "계산 가능한 표본이 부족합니다."}
            </p>
          )}
          <dl className="lab-metrics">
            <div>
              <dt><Term term="Pearson" /></dt>
              <dd>{coefficient(result.pearson)}</dd>
            </div>
            <div>
              <dt><Term term="Spearman" /></dt>
              <dd>{coefficient(result.spearman)}</dd>
            </div>
            <div>
              <dt><Term term="관측 쌍" /></dt>
              <dd>
                {result.sample_count}
                <small>독립 표본 수로 해석하지 않습니다.</small>
              </dd>
            </div>
            <div>
              <dt>사용 구간</dt>
              <dd className="lab-range">
                {result.used_start?.slice(0, 7) || "—"}
                <span>~ {result.used_end?.slice(0, 7) || "—"}</span>
              </dd>
            </div>
          </dl>
          {result.pairs.length > 0 && (
            <>
              <AnalysisPlot
                analysis={result}
                kind="comparison"
                xLabel={xName}
                yLabel={yName}
                unit={unit}
              />
              <div className="lab-chart-grid">
                <AnalysisPlot
                  analysis={result}
                  kind="scatter"
                  xLabel={xName}
                  yLabel={yName}
                  unit={unit}
                />
                <AnalysisPlot
                  analysis={result}
                  kind="rolling"
                  xLabel={xName}
                  yLabel={yName}
                  unit={unit}
                />
              </div>
              <details className="data-table">
                <summary>
                  분석 관측값 <span>{result.pairs.length}쌍</span>
                </summary>
                <div className="table-scroll">
                  <table>
                    <caption className="sr-only">
                      변환 후 월별 분석 입력값
                    </caption>
                    <thead>
                      <tr>
                        <th>관측 월</th>
                        <th>X ({unit})</th>
                        <th>Y ({unit})</th>
                      </tr>
                    </thead>
                    <tbody>
                      {displayedPairs.map((pair) => (
                        <tr key={pair.month}>
                          <td>{pair.month.slice(0, 7)}</td>
                          <td>{pair.x}</td>
                          <td>{pair.y}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="pagination">
                  <button
                    type="button"
                    disabled={tablePage === 0}
                    onClick={() => setTablePage(tablePage - 1)}
                  >
                    이전
                  </button>
                  <span>
                    {tablePage + 1} / {Math.ceil(result.pairs.length / 12)}
                  </span>
                  <button
                    type="button"
                    disabled={(tablePage + 1) * 12 >= result.pairs.length}
                    onClick={() => setTablePage(tablePage + 1)}
                  >
                    다음
                  </button>
                </div>
              </details>
            </>
          )}
          <div className="lab-lags">
            <h3>시차별 상관관계</h3>
            <p className="lab-method">
              양의 시차 k는 X(t)와 Y(t+k)를 비교합니다. 표의 모든 시차는 탐색
              결과이며 선행성·예측력을 입증하지 않습니다.
            </p>
            <div className="table-scroll">
              <table>
                <caption className="sr-only">
                  시차별 관측 쌍과 Pearson, Spearman
                </caption>
                <thead>
                  <tr>
                    <th><Term term="시차">시차 (개월)</Term></th>
                    <th>관측 쌍</th>
                    <th><Term term="Pearson" /></th>
                    <th><Term term="Spearman" /></th>
                    <th>상태</th>
                  </tr>
                </thead>
                <tbody>
                  {result.lags.map((lag) => (
                    <tr key={lag.lag}>
                      <td>
                        {lag.lag > 0 ? "+" : ""}
                        {lag.lag}
                      </td>
                      <td>{lag.n}</td>
                      <td>{coefficient(lag.pearson)}</td>
                      <td>{coefficient(lag.spearman)}</td>
                      <td>
                        {lag.reason
                          ? reasons[lag.reason] || lag.reason
                          : "계산됨"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
          {result.rolling.length > 0 && (
            <details className="data-table">
              <summary>이동 상관관계 수치</summary>
              <div className="table-scroll">
                <table>
                  <caption className="sr-only">
                    월별 이동 창의 관측 쌍과 상관계수
                  </caption>
                  <thead>
                    <tr>
                      <th>관측 월</th>
                      <th>관측 쌍</th>
                      <th><Term term="Pearson" /></th>
                      <th><Term term="Spearman" /></th>
                      <th>상태</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.rolling.map((row) => (
                      <tr key={row.month}>
                        <td>{row.month.slice(0, 7)}</td>
                        <td>{row.n}</td>
                        <td>{coefficient(row.pearson)}</td>
                        <td>{coefficient(row.spearman)}</td>
                        <td>
                          {row.reason
                            ? reasons[row.reason] || row.reason
                            : "계산됨"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          )}
          <p className="lab-quality">
            PROVISIONAL 입력이 포함된 분석은 잠정 결과입니다. 상관계수의 크기를
            데이터 품질이나 위험 확률로 해석하지 마세요.
          </p>
          <div className="lab-provenance">
            <h3>출처와 해석 범위</h3>
            <p>
              <a
                href={result.x_indicator.source_url}
                target="_blank"
                rel="noreferrer"
              >
                {xName} · {result.x_indicator.institution} ↗
              </a>
            </p>
            <p>{result.x_indicator.citation}</p>
            <p>
              <a
                href={result.y_indicator.source_url}
                target="_blank"
                rel="noreferrer"
              >
                {yName} · {result.y_indicator.institution} ↗
              </a>
            </p>
            <p>{result.y_indicator.citation}</p>
            <p>
              원본 수준의 상관은 공통 추세의 영향을 받을 수 있습니다. 여러
              시차를 탐색하면 우연히 큰 상관이 나올 수 있습니다. 관측 쌍의 수는
              독립 표본 수가 아닙니다.
            </p>
            {result.warnings.length > 0 && (
              <details>
                <summary>
                  엔진 품질·분석 경고 ({result.warnings.length})
                </summary>
                <ul>
                  {result.warnings.map((warning, index) => (
                    <li key={index}>{warning}</li>
                  ))}
                </ul>
              </details>
            )}
          </div>
        </section>
      )}
      <footer>
        <span>파산방지위원회 / Anti-Broke Committee</span>
        <Link href="/">대시보드로</Link>
      </footer>
    </main>
  );
}
