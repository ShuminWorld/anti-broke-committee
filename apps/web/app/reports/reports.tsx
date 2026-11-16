"use client";

import Link from "next/link";
import Term from "../term";
import { useEffect, useRef, useState } from "react";
import { kst, names, unitLabel, changeUnitLabel } from "../data";
import { grades, qualities, type Grade } from "../risks/data";
import { deliveryLabels, type Notifications, type Report, type ReportSummary } from "./data";
import { renderReport } from "./export";

const endpoint = "/api/v1/reports";
const pageSize = 10;

export default function Reports() {
  const [report, setReport] = useState<Report | null>(null);
  const [history, setHistory] = useState<ReportSummary[]>([]);
  const [offset, setOffset] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const [notifications, setNotifications] = useState<Notifications | null>(null);
  const [readError, setReadError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [rendering, setRendering] = useState(false);
  const [error, setError] = useState("");
  const [files, setFiles] = useState<{ pdf: string; pngs: string[] } | null>(null);
  const request = useRef<AbortController | null>(null);
  const urls = useRef<string[]>([]);
  const currentReport = useRef<number | null>(null);

  function releaseFiles() {
    urls.current.forEach(url => URL.revokeObjectURL(url));
    urls.current = [];
    setFiles(null);
  }
  useEffect(() => () => {
    request.current?.abort();
    currentReport.current = null;
    urls.current.forEach(url => URL.revokeObjectURL(url));
  }, []);
  useEffect(() => {
    const ctrl = new AbortController();
    async function read() {
      const [reports, alerts] = await Promise.allSettled([
        fetch(endpoint + "?limit=" + (pageSize + 1) + "&offset=" + offset, { signal: ctrl.signal, cache: "no-store" }).then(async response => {
          if (!response.ok) throw new Error();
          return response.json();
        }),
        fetch("/api/v1/notifications?limit=10", { signal: ctrl.signal, cache: "no-store" }).then(async response => {
          if (!response.ok) throw new Error();
          return response.json();
        }),
      ]);
      if (ctrl.signal.aborted) return;
      setReadError(reports.status === "rejected");
      if (reports.status === "fulfilled") setHistory(reports.value.items);
      setNotifications(alerts.status === "fulfilled" ? alerts.value : null);
    }
    void read();
    return () => ctrl.abort();
  }, [offset, refresh]);

  async function load(id?: number) {
    request.current?.abort();
    const ctrl = new AbortController();
    request.current = ctrl;
    setBusy(true); setError("");
    try {
      const response = await fetch(id ? endpoint + "/" + id : endpoint, {
        method: id ? "GET" : "POST", headers: id ? undefined : { "Content-Type": "application/json" },
        body: id ? undefined : "{}", signal: ctrl.signal, cache: "no-store",
      });
      if (!response.ok) throw new Error();
      const result: Report = await response.json();
      if (!result.report_id || !Array.isArray(result.rows)) throw new Error();
      if (ctrl.signal.aborted) return;
      releaseFiles(); currentReport.current = result.report_id; setReport(result);
      if (!id) { setOffset(0); setRefresh(value => value + 1); }
    } catch {
      if (!ctrl.signal.aborted) setError("보고서를 확인하지 못했습니다. 저장된 보고서 이력을 새로고침해 주세요.");
    } finally {
      if (!ctrl.signal.aborted) setBusy(false);
    }
  }

  async function prepareImages() {
    if (!report) return;
    const id = report.report_id;
    setRendering(true); setError("");
    try {
      const result = await renderReport(id, kst(report.as_of), report.rows);
      if (currentReport.current !== id) return;
      releaseFiles();
      const pdf = URL.createObjectURL(result.pdf);
      const pngs = result.pngs.map(blob => URL.createObjectURL(blob));
      urls.current = [pdf, ...pngs]; setFiles({ pdf, pngs });
    } catch {
      setError("이미지를 만들지 못했습니다. 이미지·PDF 준비를 다시 눌러 주세요.");
    } finally { setRendering(false); }
  }

  return <main className="reports-page">
    <header className="masthead">
      <Link href="/" className="brand"><span>파산방지위원회<small>Anti-Broke Committee</small></span></Link>
      <nav aria-label="주요 메뉴"><Link href="/">시장 개요</Link><Link href="/#explorer">지표 탐색</Link><Link href="/correlation">상관관계 분석</Link><Link href="/risks">위험 모니터</Link><Link href="/validation">역사적 검증</Link><Link href="/reports" aria-current="page">보고서</Link><Link href="/operations">운영</Link><Link href="/glossary">용어사전</Link></nav>
    </header>
    <section className="overview">
      <h1>보고서</h1>
      <p className="intro">저장된 지표와 분석 결과를 한 시점의 보고서로 보관하고 내려받습니다.</p>
      <button className="report-primary" disabled={busy || rendering} onClick={() => void load()}>보고서 만들기</button>
      {busy && <p role="status">보고서를 불러오는 중입니다.</p>}
      {error && <p className="notice error" role="alert">{error}</p>}
    </section>
    {report && <section className="explorer report-result" aria-labelledby="report-title">
      <div className="section-heading compact"><h2 id="report-title">보고서 #{report.report_id}</h2><span className="status"><Term term={report.validation_status}>{report.validation_status}</Term></span></div>
      <p className="quiet">기준 시각 {kst(report.as_of)} · {report.algorithm_version}</p>
      <div className="report-downloads" aria-label="보고서 다운로드">
        <a href={`/reports/${report.report_id}/poster.png`} download>공유용 포스터 PNG</a>
        {["csv", "xlsx", "json"].map(format => <a key={format} href={endpoint + "/" + report.report_id + "/export/" + format}>{format.toUpperCase()} 다운로드</a>)}
        <button disabled={rendering} onClick={() => void prepareImages()}>{rendering ? "이미지 준비 중…" : "이미지·PDF 준비"}</button>
      </div>
      {files && <div className="report-downloads report-images">
        <a href={files.pdf} download={"abc-report-" + report.report_id + ".pdf"}>PDF 전체 다운로드</a>
        {files.pngs.map((url, index) => <a key={url} href={url} download={"abc-report-" + report.report_id + "-page-" + (index + 1) + ".png"}>PNG 페이지 {index + 1}</a>)}
        <span className="quiet">전체 {files.pngs.length}쪽 · PDF는 이미지 기반 문서입니다.</span>
      </div>}
      <div className="report-metrics">{report.snapshot.overview.items.map(item => <article key={item.indicator.id}>
        <p className="quiet">{item.indicator.country} · {item.indicator.id}</p><h3><Term term={item.indicator.id}>{names[item.indicator.id] ?? item.indicator.name}</Term></h3>
        <strong>{item.latest?.value ?? "—"} {unitLabel(item.indicator.unit, item.indicator.currency)}</strong>
        <p>{item.latest?.observation_date ?? "관측값 없음"} · <Term term={item.quality}>{qualities[item.quality] ?? item.quality}</Term></p>
        <p>직전 관측 대비 {item.change === null ? "산출 불가" : item.change + " " + changeUnitLabel(item.indicator.unit, item.indicator.currency)}</p>
        {item.indicator.price_basis === "source_snapshot" && <p>수집 시점의 국제 현물 환산 시세</p>}
        <a href={item.indicator.source_url} target="_blank" rel="noreferrer">원천 자료 ↗</a>
      </article>)}</div>
      <h3>한·미 위험 규칙</h3>
      <ul className="report-risks">{report.snapshot.risks.evaluations.map(rule => <li key={rule.rule_id}><span>{rule.label}</span><strong>{grades[rule.status as Grade] ?? rule.status}</strong><small>{qualities[rule.quality] ?? rule.quality}</small></li>)}</ul>
      <details className="report-details"><summary>보고서 전체 내용과 출처</summary>
        <dl>{report.rows.map((row, index) => <div key={index}><dt>{row.section} · {row.label}</dt><dd>{row.value}</dd></div>)}</dl>
      </details>
    </section>}
    <section className="explorer" aria-labelledby="report-history">
      <div className="section-heading compact"><h2 id="report-history">저장된 보고서</h2><button onClick={() => setRefresh(value => value + 1)}>새로고침</button></div>
      {readError ? <p className="notice error" role="alert">보고서 이력을 조회하지 못했습니다.</p> : history.length ? <ul className="report-history">{history.slice(0, pageSize).map(item => <li key={item.report_id}>
        <button disabled={busy || rendering} onClick={() => void load(item.report_id)}>보고서 #{item.report_id} 조회</button><span>{kst(item.as_of)}</span><small>{item.validation_status}</small>
      </li>)}</ul> : <p>저장된 보고서가 없습니다.</p>}
      {(offset > 0 || history.length > pageSize) && <div className="pagination">
        <button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - pageSize))}>이전</button><span>{offset / pageSize + 1}쪽</span>
        <button disabled={readError || history.length <= pageSize} onClick={() => setOffset(offset + pageSize)}>다음</button>
      </div>}
    </section>
    <section className="explorer" aria-labelledby="telegram-title">
      <h2 id="telegram-title">Telegram 발송</h2>
      {notifications ? <>
        <p>{notifications.enabled ? "발송 활성화" : "발송 비활성화"} · {notifications.configured ? "접속 설정 완료" : "접속 설정 필요"} · {notifications.enrolled ? "수신 등록 완료" : "수신 등록 대기"}</p>
        <p className="quiet">일일 브리핑 {notifications.daily_time} {notifications.timezone} · 마지막 확인 {notifications.last_checked_at ? kst(notifications.last_checked_at) : "—"}</p>
        {!notifications.enrolled && <p className="quiet">서버의 봇 토큰과 허용 Chat ID 설정 후, 해당 계정으로 봇에 /start를 보내 등록합니다.</p>}
        {notifications.last_error && <p className="notice error">{notifications.last_error}</p>}
        {notifications.deliveries.length ? <ul className="report-deliveries">{notifications.deliveries.map(item => <li key={item.id}><span>{item.kind === "DAILY" ? "일일 보고서" : "위험 신호"} · {deliveryLabels[item.status] ?? item.status}</span><small>{kst(item.created_at)} · 시도 {item.attempts}회 {item.error_code && "· " + item.error_code}</small></li>)}</ul> : <p>발송 이력이 없습니다.</p>}
      </> : <p>발송 상태를 조회할 수 없습니다. 새로고침으로 다시 확인하세요.</p>}
    </section>
    <footer><span>파산방지위원회 / Anti-Broke Committee</span><Link href="/">대시보드로</Link></footer>
  </main>;
}
