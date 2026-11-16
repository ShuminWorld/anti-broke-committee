"use client";

import Link from "next/link";
import Term from "../term";
import { useEffect, useRef, useState } from "react";
import { kst } from "../data";
import { actions, grades, qualities, reasons, type Evaluation, type Report } from "./data";
import "./risk.css";

function Rule({ rule }: { rule: Evaluation }) {
  const evidence = rule.evidence;
  const series = evidence.indicator_id;
  return (
    <article className="risk-rule">
      <div>
        <p className="quiet">{rule.kind === "composite" ? "복합 규칙" : "개별 규칙"} · {rule.rule_id} · v{rule.version}</p>
        <h3>{rule.label}</h3>
      </div>
      <div className="risk-verdict">
        <strong data-grade={rule.status}><Term term={rule.status}>{grades[rule.status]} <small>{rule.status}</small></Term></strong>
        <p>{reasons[rule.reason] ?? rule.reason}</p>
        <span className="quiet">입력 품질 · <Term term={rule.quality}>{qualities[rule.quality] ?? rule.quality} ({rule.quality})</Term></span>
        <details>
          <summary>판정 근거 보기</summary>
          {evidence.thresholds && <p>연속 {evidence.persistence}회 적용 · 관찰 ≥ {evidence.thresholds.WATCH}% · 경고 ≥ {evidence.thresholds.WARNING}% · 심각 ≥ {evidence.thresholds.CRITICAL}%</p>}
          {!!evidence.observation_dates?.length && <p>입력 관측일 · {evidence.observation_dates.join(", ")}</p>}
          {!!evidence.metric_values?.length && <p>{evidence.metric === "pct_change" ? "전기 대비 상승률" : "관측 금리"} · {evidence.metric_values.map(value => Number(value).toLocaleString("ko-KR", { maximumFractionDigits: 4 }) + "%").join(", ")}</p>}
          {(series === "DFF" || series === "IRSTCI01KRM156N") && <p><a href={"https://fred.stlouisfed.org/series/" + series} target="_blank" rel="noreferrer">FRED 원천 자료 · {series} ↗</a></p>}
          {evidence.components && <ul>{evidence.components.map(item => <li key={item.rule_id}>{item.rule_id} · {grades[item.status]} ({item.status}) · {qualities[item.quality] ?? item.quality}</li>)}</ul>}
          <p>입력 수정본 {evidence.input_revision_ids?.length ?? 0}건 · 당시 데이터 재현 {evidence.point_in_time_verified ? "검증됨" : "미검증"}</p>
        </details>
      </div>
    </article>
  );
}

export default function RiskMonitor() {
  const [report, setReport] = useState<Report | null>(null);
  const [pending, setPending] = useState<"read" | "evaluate" | null>("read");
  const [error, setError] = useState("");
  const active = useRef<AbortController | null>(null);

  function requestReport(evaluate: boolean) {
    active.current?.abort();
    const controller = new AbortController();
    active.current = controller;
    fetch(evaluate ? "/api/v1/risks/evaluate" : "/api/v1/risks", {
      method: evaluate ? "POST" : "GET", cache: "no-store", signal: controller.signal,
    }).then(async response => {
      if (!response.ok) throw new Error();
      const data: Report = await response.json();
      if (!Array.isArray(data.evaluations) || !Array.isArray(data.events)) throw new Error();
      if (!controller.signal.aborted) setReport(data);
    }).catch(() => {
      if (!controller.signal.aborted) setError(evaluate ? "위험 평가 결과를 확인하지 못했습니다." : "저장된 평가를 불러오지 못했습니다.");
    }).finally(() => {
      if (!controller.signal.aborted) setPending(null);
    });
  }
  useEffect(() => {
    void requestReport(false);
    return () => active.current?.abort();
  }, []);
  function refresh(evaluate: boolean) {
    setPending(evaluate ? "evaluate" : "read");
    setError("");
    void requestReport(evaluate);
  }

  return (
    <main>
      <header className="masthead">
        <Link href="/" className="brand"><span>파산방지위원회<small>Anti-Broke Committee</small></span></Link>
        <nav aria-label="주요 메뉴">
          <Link href="/">시장 개요</Link><Link href="/#explorer">지표 탐색</Link>
          <Link href="/correlation">상관관계 분석</Link><Link href="/risks" aria-current="page">위험 모니터</Link>
          <Link href="/validation">역사적 검증</Link>
          <Link href="/reports">보고서</Link><Link href="/operations">운영</Link><Link href="/glossary">용어사전</Link>
        </nav>
      </header>
      <section className="overview risk-head" aria-labelledby="risk-title">
        <h1 id="risk-title">위험 모니터</h1>
        <p className="intro">미국과 한국의 금리 조건을 평가하고 신호의 발생부터 해제까지 추적합니다.</p>
        <p className="risk-policy"><strong><Term term="EXPERIMENTAL">실험 규칙 · EXPERIMENTAL</Term></strong> 운영 알림에는 별도의 검증과 승인이 필요합니다. <Link href="/validation">과거 신호 검증하기</Link></p>
        <div className="risk-toolbar">
          <span className="quiet">최근 평가 · {report?.evaluated_at ? kst(report.evaluated_at) : "—"}</span>
          <button disabled={pending !== null} onClick={() => refresh(true)}>{pending === "evaluate" ? "평가 중…" : "현재 데이터 평가"}</button>
        </div>
        {error && <div className="notice error" role="alert">{error}<button onClick={() => refresh(false)}>저장된 결과 다시 조회</button></div>}
        {pending && <p className="quiet" role="status">{pending === "read" ? "저장된 평가를 조회하고 있습니다." : "규칙을 평가하고 있습니다."}</p>}
      </section>
      {report && <>
        <section className="explorer" aria-labelledby="rules-heading">
          <div className="section-heading compact"><h2 id="rules-heading">규칙별 판정</h2></div>
          {report.evaluations.length ? report.evaluations.map(rule => <Rule key={rule.rule_id + "/" + rule.version} rule={rule} />) :
            <p className="intro">아직 저장된 평가가 없습니다. 현재 데이터 평가를 실행해 첫 판정을 확인하세요.</p>}
        </section>
        <section className="explorer" aria-labelledby="events-heading">
          <div className="section-heading compact"><h2 id="events-heading">위험 이벤트 이력</h2><span className="quiet">최근 {report.events.length}건</span></div>
          {report.events.length ? report.events.map(event => (
            <details className="risk-event" key={event.id}>
              <summary>
                <span>{event.closed_at ? "해제" : "진행 중"} · {report.evaluations.find(rule => rule.rule_id === event.rule_id && rule.version === event.version)?.label || event.rule_id}</span>
                <small>발생 {kst(event.opened_at)}</small>
              </summary>
              <p>{event.rule_id} · v{event.version} · 최고 {grades[event.peak_status]} · 마지막 확인 {kst(event.last_seen_at)}</p>
              <ol>{event.transitions.map((step, index) => <li key={index}>{kst(step.at)} · {actions[step.action]} · {grades[step.status]}</li>)}</ol>
              {event.closed_at && <p>해제 시각 {kst(event.closed_at)}</p>}
            </details>
          )) : <p className="intro">기록된 위험 이벤트가 없습니다.</p>}
        </section>
      </>}
      <footer><span>파산방지위원회 / Anti-Broke Committee</span><Link href="/">대시보드로</Link></footer>
    </main>
  );
}
