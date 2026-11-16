"use client";

import Link from "next/link";
import Term from "../term";
import { useEffect, useRef, useState } from "react";
import { kst } from "../data";
import { modes, periodError, rules, type Backtest, type Parameters, type Summary } from "./data";
import Results from "./results";

const endpoint = "/api/v1/backtests";
const pageSize = 10;

export default function Validation({ today, lastMonthEnd }: { today: string; lastMonthEnd: string }) {
  const [params, setParams] = useState<Parameters>({ rule_id: "kr-call-rise", start: "2000-01-01", end: lastMonthEnd, mode: "strict" });
  const [run, setRun] = useState<Backtest | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [history, setHistory] = useState<Summary[]>([]);
  const [historyError, setHistoryError] = useState(false);
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [offset, setOffset] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const active = useRef<AbortController | null>(null);
  const validation = periodError(params.start, params.end, today);

  useEffect(() => () => active.current?.abort(), []);
  useEffect(() => {
    const ctrl = new AbortController();
    async function load() {
      try {
        const response = await fetch(endpoint + "?limit=" + (pageSize + 1) + "&offset=" + offset, { cache: "no-store", signal: ctrl.signal });
        if (!response.ok) throw new Error();
        const data = await response.json();
        if (!Array.isArray(data.items)) throw new Error();
        if (!ctrl.signal.aborted) setHistory(data.items);
      } catch {
        if (!ctrl.signal.aborted) setHistoryError(true);
      } finally {
        if (!ctrl.signal.aborted) setLoadingHistory(false);
      }
    }
    void load();
    return () => ctrl.abort();
  }, [offset, refresh]);

  function loadHistory(nextOffset: number) {
    setHistoryError(false);
    setLoadingHistory(true);
    setOffset(nextOffset);
    setRefresh(value => value + 1);
  }

  async function loadRun(id?: number) {
    active.current?.abort();
    const ctrl = new AbortController();
    active.current = ctrl;
    setBusy(true);
    setError("");
    try {
      const response = await fetch(id ? endpoint + "/" + id : endpoint, {
        method: id ? "GET" : "POST", body: id ? undefined : JSON.stringify(params),
        headers: id ? undefined : { "Content-Type": "application/json" },
        signal: ctrl.signal, cache: "no-store",
      });
      if (!response.ok) throw new Error();
      const data: Backtest = await response.json();
      if (!data.run_id || !Array.isArray(data.result?.splits)) throw new Error();
      if (!ctrl.signal.aborted) {
        setRun(data);
        if (!id) loadHistory(0);
      }
    } catch {
      if (!ctrl.signal.aborted) setError(id ? "선택한 실행 결과를 조회하지 못했습니다." : "실행 결과를 확인하지 못했습니다. 저장된 실행 이력을 확인하세요.");
    } finally {
      if (!ctrl.signal.aborted) setBusy(false);
    }
  }

  return <main className="validation-page">
    <header className="masthead">
      <Link href="/" className="brand"><span>파산방지위원회<small>Anti-Broke Committee</small></span></Link>
      <nav aria-label="주요 메뉴"><Link href="/">시장 개요</Link><Link href="/#explorer">지표 탐색</Link>
        <Link href="/correlation">상관관계 분석</Link><Link href="/risks">위험 모니터</Link><Link href="/validation" aria-current="page">역사적 검증</Link><Link href="/reports">보고서</Link><Link href="/operations">운영</Link><Link href="/glossary">용어사전</Link></nav>
    </header>
    <section className="overview" aria-labelledby="validation-title">
      <h1 id="validation-title">역사적 검증</h1>
      <p className="intro">월말의 위험 신호가 이후 <Term term="IRSTCI01KRM156N">한국 콜금리</Term> 상승을 얼마나 앞서 포착했는지 확인합니다.</p>
      <form onSubmit={event => { event.preventDefault(); if (!validation && !busy) void loadRun(); }}>
        <div className="filters validation-filters">
          <label>위험 규칙<select value={params.rule_id} onChange={e => setParams({ ...params, rule_id: e.target.value })}>{Object.entries(rules).map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></label>
          <label>검증 모드<select value={params.mode} onChange={e => setParams({ ...params, mode: e.target.value as Parameters["mode"] })}>{Object.entries(modes).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
          <label>시작일<input type="date" required min="2000-01-01" max={today} value={params.start} onChange={e => setParams({ ...params, start: e.target.value })} /></label>
          <label>종료일<input type="date" required min="2000-01-01" max={today} value={params.end} onChange={e => setParams({ ...params, end: e.target.value })} /></label>
        </div>
        <div className="validation-submit"><p className="quiet">{validation || (params.mode === "strict" ? "각 월말에 이용 가능했던 수정본으로 신호를 복원합니다." : "최신 수정본을 관측월에 배치합니다. 당시 알 수 없었던 값이 포함될 수 있습니다.")}</p>
          <button disabled={!!validation || busy}>백테스트 실행</button></div>
      </form>
      <details className="validation-method" open><summary>사건과 평가 기준</summary>
        <p>한국 콜금리가 전월보다 <Term term="%p">0.25%p</Term> 이상 오른 첫 달을 사건으로 정의합니다. 한 번의 연속 상승 기간은 한 사건으로 세고, 경고·심각 등급으로 진입한 신호를 다음 3개월의 사건과 한 번씩 짝짓습니다.</p>
        <p>기간을 학습·검증·테스트 순으로 나눕니다. 각 구간 안에서 3개월 결과를 관측할 수 있고 필요한 자료가 있는 월만 평가합니다. 비교 기준은 매 분기의 첫 달에 경보를 내는 방식입니다.</p>
      </details>
      {busy && <p className="quiet" role="status">실행 결과를 불러오는 중입니다.</p>}
      {error && <p className="notice error" role="alert">{error}</p>}
    </section>
    {run && <Results run={run} />}
    <section className="explorer" aria-labelledby="history-heading">
      <div className="section-heading compact"><h2 id="history-heading">저장된 실행 이력</h2><button className="validation-link" disabled={loadingHistory} onClick={() => loadHistory(0)}>새로고침</button></div>
      {loadingHistory ? <p className="quiet" role="status">이력을 조회하는 중입니다.</p> : historyError ? <p className="notice error" role="alert">실행 이력을 조회하지 못했습니다.</p> :
        history.length > 0 ? <ul className="validation-history">{history.slice(0, pageSize).map(item => <li key={item.run_id}>
          <button className="validation-link" disabled={busy} onClick={() => void loadRun(item.run_id)}>실행 #{item.run_id} 조회</button>
          <span>{rules[item.parameters.rule_id] ?? item.parameters.rule_id} · {modes[item.parameters.mode]}</span>
          <small>{item.parameters.start} ~ {item.parameters.end}<br />{kst(item.created_at)}</small>
        </li>)}</ul> : <p className="intro">저장된 실행이 없습니다.</p>}
      {(offset > 0 || history.length > pageSize) && <div className="pagination">
        <button disabled={loadingHistory || offset === 0} onClick={() => loadHistory(Math.max(0, offset - pageSize))}>이전</button>
        <span>{Math.floor(offset / pageSize) + 1}쪽</span>
        <button disabled={loadingHistory || historyError || history.length <= pageSize} onClick={() => loadHistory(offset + pageSize)}>다음</button>
      </div>}
    </section>
    <footer><span>파산방지위원회 / Anti-Broke Committee</span><Link href="/">대시보드로</Link></footer>
  </main>;
}
