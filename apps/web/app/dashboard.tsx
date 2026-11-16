"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import Chart from "./chart";
import Term from "./term";
import {
  countries,
  frequencies,
  kst,
  loadSeries,
  names,
  displayValue,
  unitLabel,
  presetStart,
  type Indicator,
  type Observation,
  type SeriesPage,
} from "./data";
type Overview = {
  items: {
    indicator: Indicator;
    latest: Observation | null;
    freshness: string;
  }[];
  total: number;
};
type Result = {
  key: string;
  data?: SeriesPage;
  error?: string;
};
const fresh: Record<string, string> = {
  CURRENT: "갱신 주기 이내",
  STALE: "갱신 지연",
  MISSING: "데이터 없음",
};
const periods: [number | null, string][] = [
  [1, "1년"],
  [5, "5년"],
  [null, "전체"],
];

export default function Dashboard({ today }: { today: string }) {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [catalog, setCatalog] = useState<Indicator[]>([]);
  const [overviewError, setOverviewError] = useState("");
  const [retry, setRetry] = useState(0);
  const [country, setCountry] = useState("US");
  const [code, setCode] = useState("DFF");
  const [start, setStart] = useState(presetStart(1, today));
  const [end, setEnd] = useState(today);
  const [result, setResult] = useState<Result | null>(null);
  const [tablePage, setTablePage] = useState(0);
  const key = [code, start, end, retry].join("/");
  const invalid =
    !start || !end || start > end || start < "2000-01-01" || end > today;
  const data = result?.key === key ? result.data : undefined;
  const error = result?.key === key ? result.error : undefined;
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const [summary, indicators] = await Promise.all([
          fetch("/api/v1/overview", {
            signal: controller.signal,
            cache: "no-store",
          }),
          fetch("/api/v1/indicators", {
            signal: controller.signal,
            cache: "no-store",
          }),
        ]);
        if (!summary.ok || !indicators.ok)
          throw new Error("시장 현황을 불러오지 못했습니다.");
        const [overviewData, catalogData] = await Promise.all([
          summary.json(),
          indicators.json(),
        ]);
        if (!controller.signal.aborted) {
          setOverview(overviewData);
          setCatalog(catalogData.items);
          setOverviewError("");
        }
      } catch {
        if (!controller.signal.aborted)
          setOverviewError(
            "시장 현황에 연결할 수 없습니다. API와 DB 상태를 확인해 주세요.",
          );
      }
    }
    void load();
    return () => controller.abort();
  }, [retry]);
  useEffect(() => {
    if (invalid) return;
    const controller = new AbortController();
    loadSeries(code, start, end, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setResult({ key, data });
      })
      .catch((error) => {
        if (!controller.signal.aborted)
          setResult({
            key,
            error:
              error instanceof Error ? error.message : "조회에 실패했습니다.",
          });
      });
    return () => controller.abort();
  }, [code, start, end, key, invalid]);
  function chooseCountry(value: string) {
    const indicator = catalog.find((item) => item.country === value);
    if (!indicator) return;
    setCountry(value);
    setCode(indicator.id);
    setTablePage(0);
  }
  const selected = catalog.find((indicator) => indicator.id === code) ?? data?.indicator;
  const availableCountries = new Set(catalog.map((item) => item.country));
  const rows = data?.items || [];
  const last = rows.filter((row) => row.value !== null).at(-1);
  const recent = [...rows].reverse();
  const pageRows = recent.slice(tablePage * 10, tablePage * 10 + 10);
  const missing = rows.filter((row) => row.value === null).length;
  return (
    <main>
      <header className="masthead">
        <Link href="/" className="brand">
          <span>
            파산방지위원회<small>Anti-Broke Committee</small>
          </span>
        </Link>
        <nav aria-label="주요 메뉴">
          <a href="#overview">시장 개요</a>
          <a href="#explorer">지표 탐색</a>
          <Link href="/correlation">상관관계 분석</Link>
          <Link href="/risks">위험 모니터</Link>
          <Link href="/validation">역사적 검증</Link>
          <Link href="/reports">보고서</Link><Link href="/operations">운영</Link><Link href="/glossary">용어사전</Link>
        </nav>
      </header>
      <section
        id="overview"
        className="overview"
        aria-labelledby="overview-title"
      >
        <div className="section-heading">
          <div>
            <p className="eyebrow">GLOBAL MACRO</p>
            <h1 id="overview-title">세계 경제를 읽는 시간</h1>
            <p className="intro">
              금리·주가지수·금 현물 가격의 관측일과 출처를 확인합니다.
            </p>
          </div>
          <span className="date-label">
            {today.replaceAll("-", ".")}
            <small>조회 기준일 · UTC</small>
          </span>
        </div>
        {overviewError ? (
          <div className="notice error" role="alert">
            {overviewError}
            <button onClick={() => setRetry(retry + 1)}>다시 연결</button>
          </div>
        ) : !overview ? (
          <p className="notice" role="status">
            시장 현황을 불러오는 중입니다…
          </p>
        ) : (
          <div className="metrics">
            {overview.items.map((item) => (
              <article className="metric" key={item.indicator.id}>
                <div className="metric-top">
                  <span>
                    {countries[item.indicator.country] ?? item.indicator.country} ·{" "}
                    {item.indicator.calendar === "business" ? "거래일별" : frequencies[item.indicator.frequency]}
                  </span>
                  <span className={`status ${item.freshness.toLowerCase()}`}>
                    <Term term={item.freshness}>{fresh[item.freshness] || item.freshness}</Term>
                  </span>
                </div>
                <h2><Term term={item.indicator.id}>{names[item.indicator.id] || item.indicator.name}</Term></h2>
                <p className="metric-value" data-unit={item.indicator.unit}>
                  {item.latest?.value == null ? "—" : displayValue(item.latest.value, item.indicator.unit)}
                  {item.latest?.value !== null &&
                    item.latest?.value !== undefined && <span>{unitLabel(item.indicator.unit, item.indicator.currency)}</span>}
                </p>
                <div className="metric-bottom">
                  <span><Term term="관측일" /> {item.latest?.observation_date || "없음"}</span>
                  <span>
                    <Term term={item.latest?.quality || "MISSING"}>{item.latest?.quality === "PROVISIONAL"
                      ? "잠정 데이터"
                      : item.latest?.quality || "미수집"}</Term>
                  </span>
                </div>
                <p className="metric-source">
                  <a
                    href={item.indicator.source_url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    {item.indicator.source} · {item.indicator.institution} ↗
                  </a>
                </p>
              </article>
            ))}
          </div>
        )}
        <p className="scope-note">
          지표마다 단위와 관측 주기가 다릅니다. 각 관측일과 품질 상태를 함께 확인하세요.
        </p>
      </section>
      <section
        id="explorer"
        className="explorer"
        aria-labelledby="explorer-title"
      >
        <div className="section-heading compact">
          <div>
            <p className="eyebrow">MARKET EXPLORER</p>
            <h2 id="explorer-title">시장의 흐름</h2>
          </div>
          <span className="quiet">원본값{selected ? " · " + unitLabel(selected.unit, selected.currency) : ""}</span>
        </div>
        <div className="filters">
          <label>
            국가·경제권
            <select
              aria-label="국가"
              value={country}
              onChange={(event) => chooseCountry(event.target.value)}
            >
              {Array.from(availableCountries.size ? availableCountries : [country]).map(value =>
                <option key={value} value={value}>{countries[value] ?? value}</option>
              )}
            </select>
          </label>
          <label className="indicator-filter">
            지표
            <select
              aria-label="지표"
              value={code}
              onChange={(event) => {
                setCode(event.target.value);
                setTablePage(0);
              }}
            >
              {(catalog.length
                ? catalog
                : [{ id: code, country, name: names[code] }]
              )
                .filter((indicator) => indicator.country === country)
                .map((indicator) => (
                  <option key={indicator.id} value={indicator.id}>
                    {names[indicator.id] || indicator.name}
                  </option>
                ))}
            </select>
          </label>
          <label>
            시작일
            <input
              type="date"
              value={start}
              min="2000-01-01"
              max={end || today}
              onChange={(event) => {
                setStart(event.target.value);
                setTablePage(0);
              }}
            />
          </label>
          <label>
            종료일
            <input
              type="date"
              value={end}
              min={start || "2000-01-01"}
              max={today}
              onChange={(event) => {
                setEnd(event.target.value);
                setTablePage(0);
              }}
            />
          </label>
        </div>
        <div className="period-bar">
          <div className="presets" aria-label="조회 기간">
            {periods.map(([years, label]) => (
              <button
                key={label}
                className={
                  start === presetStart(years, today) && end === today
                    ? "active"
                    : ""
                }
                onClick={() => {
                  setStart(presetStart(years, today));
                  setEnd(today);
                  setTablePage(0);
                }}
              >
                {label}
              </button>
            ))}
          </div>
          <span className="quiet">
            {data
              ? `관측 ${rows.length.toLocaleString()}건 · 결측 ${missing}건`
              : "기간을 선택해 조회하세요"}
          </span>
        </div>
        {invalid ? (
          <p className="notice error" role="alert">
            2000-01-01부터 오늘까지 유효한 시작일과 종료일을 선택해 주세요.
          </p>
        ) : error ? (
          <div className="notice error" role="alert">
            {error}
            <button onClick={() => setRetry(retry + 1)}>다시 조회</button>
          </div>
        ) : !data ? (
          <p className="notice chart-loading" role="status">
            시계열을 불러오는 중입니다…
          </p>
        ) : !rows.length ? (
          <p className="notice chart-loading" role="status">
            선택한 기간에 수집된 관측값이 없습니다.
          </p>
        ) : (
          <>
            <div className="chart-heading">
              <div>
                <h3><Term term={code}>{names[code] || data.indicator.name}</Term></h3>
                <p>
                  {last ? (
                    <>
                      <strong>{displayValue(last.value!, data.indicator.unit)} {unitLabel(data.indicator.unit, data.indicator.currency)}</strong>
                      <span>
                        선택 구간 마지막 숫자 관측 · {last.observation_date}
                      </span>
                    </>
                  ) : (
                    "선택 구간 전체 결측"
                  )}
                </p>
              </div>
              <span className={`status ${data.freshness.toLowerCase()}`}>
                <Term term={data.freshness}>{fresh[data.freshness] || data.freshness}</Term>
              </span>
            </div>
            <Chart
              key={key}
              rows={rows}
              frequency={data.indicator.frequency}
              title={names[code] || data.indicator.name}
              unit={unitLabel(data.indicator.unit, data.indicator.currency)}
              calendar={data.indicator.calendar}
            />
            <p className="chart-caption">
              원본값을 표시합니다. 결측과 누락 구간은 선을 끊고,
              거래일 자료에서는 주말을 건너 이어 표시합니다.
              {data.indicator.calendar === "business" && " 휴장일 포함 공백은 결측으로 확정하지 않습니다."}
              {code === "GOLD_KRW" && " 국제 금 현물 환산가는 최초 수집일부터 기록하며, 국내 소매 판매가와 차이가 날 수 있습니다."}
            </p>
            <details className="data-table">
              <summary>
                관측값 확인 <span>{rows.length.toLocaleString()}건</span>
              </summary>
              <div className="table-scroll">
                <table>
                  <caption className="sr-only">
                    선택 기간 관측값, 최신 관측일순
                  </caption>
                  <thead>
                    <tr>
                      <th><Term term="관측일" /></th>
                      <th>값 ({unitLabel(data.indicator.unit, data.indicator.currency)})</th>
                      <th>품질</th>
                      <th>수집 시각 (<Term term="KST" />)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {pageRows.map((row) => (
                      <tr key={row.observation_date}>
                        <td>{row.observation_date}</td>
                        <td>{row.value ?? "결측"}</td>
                        <td><Term term={row.quality} /></td>
                        <td>{kst(row.retrieved_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="pagination">
                <button
                  disabled={!tablePage}
                  onClick={() => setTablePage(tablePage - 1)}
                >
                  이전
                </button>
                <span>
                  {tablePage + 1} / {Math.ceil(rows.length / 10)}
                </span>
                <button
                  disabled={(tablePage + 1) * 10 >= rows.length}
                  onClick={() => setTablePage(tablePage + 1)}
                >
                  다음
                </button>
              </div>
            </details>
          </>
        )}
        <div className="provenance">
          <div>
            <p className="eyebrow">SOURCE & QUALITY</p>
            <h3>숫자 뒤의 출처</h3>
            {selected && <a
              href={selected.source_url}
              target="_blank"
              rel="noreferrer"
            >
              {selected.institution}{" "}
              ↗
            </a>}
            <p>{selected?.citation || "지표 정보를 불러온 뒤 출처를 표시합니다."}</p>
          </div>
          <dl>
            <div>
              <dt>주기 / 단위</dt>
              <dd>
                {selected ? `${selected.calendar === "business" ? "거래일별" : frequencies[selected.frequency]} / ${unitLabel(selected.unit, selected.currency)}` : "조회 후 표시"}
              </dd>
            </div>
            <div>
              <dt>선택 구간 마지막 수집</dt>
              <dd>{last ? kst(last.retrieved_at) : "조회 후 표시"}</dd>
            </div>
            {selected?.price_basis && <div>
              <dt>가격 기준</dt>
              <dd>{({ source_snapshot: "수집 시점 시세", daily_close: "일별 종가" } as Record<string, string>)[selected.price_basis] ?? selected.price_basis}</dd>
            </div>}
            {data && <div>
              <dt>관측 구간 공백</dt>
              <dd>{data.quality_summary.absent_period_count === null
                ? "휴장일을 포함하므로 공백 수 미산정"
                : `${data.quality_summary.absent_period_count}개 기간`}</dd>
            </div>}
            <div>
              <dt>최초 발표 시각</dt>
              <dd>{last ? kst(last.release_at) : "제공되지 않음"}</dd>
            </div>
            <div>
              <dt><Term term="이용가능 시각" /></dt>
              <dd>{last ? kst(last.available_at) : "조회 후 표시"}</dd>
            </div>
            <div>
              <dt><Term term="과거 시점 재현" /></dt>
              <dd>미검증 · 최신 수정본 기반</dd>
            </div>
          </dl>
        </div>
        <p className="quality-note">
          <Term term="PROVISIONAL" />은 잠정 품질 상태입니다. 출처의 숫자 대조와 과거 시점 재현
          검증은 별도로 확인해야 합니다.
        </p>
      </section>
      <footer>
        <span>
          파산방지위원회 <span className="quiet">/ Anti-Broke Committee</span>
        </span>
        <a href="/health">웹 상태</a>
      </footer>
    </main>
  );
}
