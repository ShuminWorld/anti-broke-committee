import Link from "next/link";
import Term from "../term";
import { kst, names } from "../data";
import { jobNames, loadOperations, states } from "./data";
import "./operations.css";

export const dynamic = "force-dynamic";

function Time({ value }: { value: string | null }) {
  return value ? <time dateTime={value}>{kst(value)}</time> : <span className="ops-muted">기록 없음</span>;
}

function State({ value }: { value: string }) {
  return <strong data-state={value} className="ops-state">{states[value] ?? "확인 불가"}</strong>;
}

export default async function OperationsPage() {
  const data = await loadOperations();
  return <main className="ops">
    <header className="masthead">
      <Link href="/" className="brand"><span>파산방지위원회<small>Anti-Broke Committee</small></span></Link>
      <nav aria-label="주요 메뉴"><Link href="/">시장 개요</Link><Link href="/#explorer">지표 탐색</Link>
        <Link href="/correlation">상관관계 분석</Link><Link href="/risks">위험 모니터</Link>
        <Link href="/validation">역사적 검증</Link><Link href="/reports">보고서</Link><Link href="/operations" aria-current="page">운영</Link><Link href="/glossary">용어사전</Link></nav>
    </header>
    <section className="overview ops-title">
      <div><h1>운영 현황</h1>
        {data && <p className="intro">조회 시각 · <Time value={data.checked_at} /></p>}
      </div>
      <form action="/operations"><button>새로고침</button></form>
    </section>
    {!data ? <p className="notice error" role="alert">운영 상태를 조회하지 못했습니다. API와 데이터베이스 연결을 확인한 후 새로고침하세요.</p> : <>
      <section className="ops-group">
        <h2>데이터 지연</h2>
        <div className="ops-metrics">{data.indicators.map(item => <article key={item.id}>
          <div className="ops-pair"><h3><Term term={item.id}>{names[item.id] ?? item.id}</Term></h3><State value={item.freshness} /></div>
          <p className="ops-number">{item.lag_days === null ? "—" : <>{item.lag_days}<small>일 경과</small></>}</p>
          <p className="ops-muted">최근 관측일 {item.observation_date ?? "없음"} · 지연 기준 {item.stale_after_days}일</p>
        </article>)}</div>
        {data.indicators.length === 0 && <p>등록된 지표가 없습니다.</p>}
      </section>
      <section className="ops-group">
        <h2>작업 이력</h2>
        {data.jobs.length ? <div className="ops-table" role="region" aria-label="작업별 실행 이력" tabIndex={0}>
          <table><thead><tr>{["작업", "최근 상태", "마지막 성공", "마지막 실패", "최근 오류"].map(title => <th key={title} scope="col">{title}</th>)}</tr></thead>
            <tbody>{data.jobs.map(job => <tr key={job.id}><th scope="row">{job.id.startsWith("collect:") ? (names[job.id.slice(8)] ?? job.id.slice(8)) + " 수집" : jobNames[job.id] ?? job.id}</th>
              <td><State value={job.status} /></td><td><Time value={job.last_success_at} /></td>
              <td><Time value={job.last_failure_at} /></td><td>{job.error_code ?? "—"}</td></tr>)}</tbody>
          </table></div> : <p>작업 기록이 없습니다.</p>}
      </section>
      <section className="ops-group">
        <div className="ops-pair"><h2><Term term="백업">데이터베이스 백업</Term></h2><State value={data.backup.status} /></div>
        <dl className="ops-backup">
          <div><dt>마지막 성공</dt><dd><Time value={data.backup.last_success_at} /></dd></div>
          <div><dt>마지막 실패</dt><dd><Time value={data.backup.last_failure_at} /></dd></div>
          <div><dt>복제본 검증</dt><dd>{data.backup.replica_verified ? "확인됨" : "미확인"}</dd></div>
          <div><dt>복원 검증</dt><dd>{data.backup.restore_verified ? "확인됨" : "미확인"}</dd></div>
          {data.backup.error_code && <div><dt>최근 오류</dt><dd>{data.backup.error_code}</dd></div>}
        </dl>
      </section>
    </>}
    <details className="ops-rerun"><summary>수동 재실행 방법</summary>
      <p>관리 서버의 프로젝트 디렉터리에서 필요한 작업을 실행하세요.</p>
      {data?.indicators.map(({ id }) => <p key={id}>{names[id] ?? id} 수집<br/><code>bash scripts/run-job.sh collect:{id}</code></p>)}
      <p>데이터베이스 백업<br/><code>bash scripts/run-job.sh backup</code></p>
    </details>
  </main>;
}
