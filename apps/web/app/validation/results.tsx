import { kst } from "../data";
import Term from "../term";
import { modes, percent, rules, segments, type Backtest, type Metrics, type Split } from "./data";

function ScoreRow({ title, scores }: { title: string; scores: Metrics }) {
  return <tr>
    <th scope="row">{title}</th>
    <td>{percent(scores.precision)}</td><td>{percent(scores.recall)}</td>
    <td>{percent(scores.false_alarm_rate)}</td>
    <td>{scores.mean_lead_months === null ? "산출 불가" : scores.mean_lead_months.toLocaleString("ko-KR", { maximumFractionDigits: 2 }) + "개월"}</td>
    <td>{scores.alerts}</td><td>{scores.events}</td><td>{scores.hits}</td>
    <td>{scores.false_alarms}</td><td>{scores.misses}</td>
    <td>{scores.false_positive_opportunities} / {scores.negative_opportunities}</td>
  </tr>;
}

function Segment({ item }: { item: Split }) {
  return <article className="validation-split">
    <header><h3>{segments[item.name]} 구간</h3>
      <span>{item.start && item.end ? item.start.slice(0, 7) + " ~ " + item.end.slice(0, 7) : "해당 월 없음"}</span>
    </header>
    <p>전체 {item.months}개월 · 평가 가능 {item.eligible_months}개월 · 판정 불가 {item.unknown_months}개월 · 관측 기간 부족 {item.censored_months}개월</p>
    <div className="table-scroll" role="region" aria-label={segments[item.name] + " 구간 성능 지표"} tabIndex={0}>
      <table><thead><tr>{["예측 방식", "정밀도", "재현율", "오경보율", "평균 선행 기간", "경보", "사건", "적중", "미적중 경보", "누락 사건", "무사건 월 중 오경보"].map(label => <th key={label} scope="col"><Term term={label}>{label}</Term></th>)}</tr></thead>
        <tbody><ScoreRow title="선택한 규칙" scores={item.metrics} /><ScoreRow title="분기 첫 달 경보" scores={item.baseline} /></tbody>
      </table>
    </div>
    <details><summary>실패 사례{item.failures.length > 0 && " · " + item.failures.length + "건 표시"}</summary>
      {item.failures.length ? <ul>{item.failures.map(failure =>
        <li key={failure.kind + failure.month}>{failure.month.slice(0, 7)} · {failure.kind === "miss" ? "사전 경보가 없었던 사건" : "사건과 짝지어지지 않은 경보"}</li>)}</ul>
        : <p>{item.eligible_months ? "기록된 실패 사례가 없습니다." : "평가 가능한 표본이 없습니다."}</p>}
    </details>
    {item.matches.length > 0 && <details><summary>적중한 경보와 사건 · {item.matches.length}건</summary>
      <ul>{item.matches.map(match => <li key={match.alert_month}>{match.alert_month.slice(0, 7)} 경보 → {match.event_month.slice(0, 7)} 사건 · {match.lead_months}개월 선행</li>)}</ul>
    </details>}
  </article>;
}

export default function Results({ run }: { run: Backtest }) {
  const { result, parameters } = run;
  const rule = run.rule_definitions.find(entry => entry.rule_id === parameters.rule_id);
  return <section className="explorer validation-results" aria-labelledby="result-heading">
    <div className="section-heading compact"><h2 id="result-heading">실행 #{run.run_id} 결과</h2>
      <span className="status">{result.status === "OK" ? "평가 가능" : "판정 불가"} · {result.status}</span></div>
    <p><strong>{rule?.label ?? rules[parameters.rule_id]}</strong> · {modes[parameters.mode]} · {parameters.start} ~ {parameters.end}</p>
    <p className="quiet">{kst(run.created_at)} · 규칙 v{rule?.version} · {run.algorithm_version} · 입력 수정본 {result.input_revision_ids.length}건</p>
    <p>저장된 사건 기준 · 한국 콜금리 전월 대비 {result.definition.target_change_pp}%p 이상 상승 시작 · 예측 기간 {result.definition.horizon_months}개월</p>
    <div className="validation-note">
      <strong><Term term="EXPERIMENTAL">실험 규칙 · EXPERIMENTAL</Term></strong>　당시 입력 자료 재현 {result.point_in_time_verified ? "검증됨" : "미검증"}. 사건 판정에는 현재 저장된 수정본을 사용하며 잠정치가 포함될 수 있습니다.
      {result.status === "UNKNOWN" && <p>평가 구간에서 신호와 이후 사건을 함께 판정할 수 있는 표본이 부족합니다. 아래에서 구간별 제외 월을 확인하세요.</p>}
    </div>
    {result.splits.map(split => <Segment item={split} key={split.name} />)}
    <p className="quiet">정밀도는 적중 경보 / 경보, 재현율은 적중 사건 / 평가 대상 사건입니다. 사건 수에는 평가 가능한 월의 예측 기간에 들어온 사건만 포함됩니다. 평가 표본이 없으면 실제 사건 유무도 판단할 수 없습니다.</p>
    <p className="quiet">오경보율은 예측 기간에 사건이 없는 평가 월 중 경보가 발생한 비율입니다. 미적중 경보 수에는 이미 다른 경보와 짝지어진 사건에 대한 경보도 포함됩니다. 분모가 0인 지표는 산출 불가로 표시합니다.</p>
  </section>;
}
