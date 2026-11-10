export const rules: Record<string, string> = {
  "kr-call-rise": "한국 콜금리 연속 상승률",
  "us-dff-level": "미국 실효 연방기금금리 수준",
  "rates-confirmation": "미국·한국 단기금리 동시 신호",
};
export const modes = { strict: "엄격한 시점 재현", retrospective: "회고 분석" };
export const segments = { train: "학습", validation: "검증", test: "테스트" };
export type Parameters = { rule_id: string; start: string; end: string; mode: keyof typeof modes };
export type Summary = { run_id: number; created_at: string; algorithm_version: string; parameters: Parameters };
export type Metrics = {
  alerts: number; events: number; hits: number; false_alarms: number; misses: number;
  negative_opportunities: number; false_positive_opportunities: number;
  precision: number | null; recall: number | null;
  false_alarm_rate: number | null; mean_lead_months: number | null;
};
export type Split = {
  name: keyof typeof segments; start: string | null; end: string | null; months: number;
  eligible_months: number; unknown_months: number; censored_months: number;
  metrics: Metrics; baseline: Metrics; failures: { kind: "false_alarm" | "miss"; month: string }[];
  matches: { alert_month: string; event_month: string; lead_months: number }[];
};
export type Backtest = Summary & {
  rule_definitions: { rule_id: string; label: string; version: string }[];
  result: {
    status: "OK" | "UNKNOWN"; point_in_time_verified: boolean;
    input_revision_ids: number[]; splits: Split[];
    definition: { target_change_pp: string; horizon_months: number; baseline: string };
  };
};

export function periodError(start: string, end: string, today: string) {
  if (!start || !end || start < "2000-01-01" || end > today || start > end)
    return "2000년 1월 1일부터 오늘 사이의 기간을 선택하세요.";
  const first = new Date(start + "T00:00:00Z");
  if (first.getUTCDate() > 1) first.setUTCMonth(first.getUTCMonth() + 1, 1);
  first.setUTCMonth(first.getUTCMonth() + 1, 0);
  return first.toISOString().slice(0, 10) > end ? "완전한 달을 하나 이상 포함하세요." : "";
}
export function percent(value: number | null) {
  return value === null ? "산출 불가" : (100 * value).toLocaleString("ko-KR", { maximumFractionDigits: 1 }) + "%";
}
