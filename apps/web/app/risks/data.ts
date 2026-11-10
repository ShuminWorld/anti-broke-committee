export type Grade = "NORMAL" | "WATCH" | "WARNING" | "CRITICAL" | "UNKNOWN";
export type Evaluation = {
  rule_id: string;
  version: string;
  label: string;
  kind: "single" | "composite";
  status: Grade;
  validation_status: string;
  quality: string;
  reason: string;
  evidence: {
    input_revision_ids: number[];
    point_in_time_verified: boolean;
    observation_dates?: string[];
    metric_values?: string[];
    metric?: string;
    indicator_id?: string;
    persistence?: number;
    thresholds?: Record<"WATCH" | "WARNING" | "CRITICAL", number>;
    components?: { rule_id: string; status: Grade; quality: string }[];
  };
};
export type RiskEvent = {
  id: number;
  rule_id: string;
  version: string;
  status: Grade;
  peak_status: Grade;
  opened_at: string;
  last_seen_at: string;
  closed_at: string | null;
  transitions: {
    at: string;
    status: Grade;
    action: "OPENED" | "ESCALATED" | "DEESCALATED" | "RESOLVED";
  }[];
};
export type Report = {
  evaluated_at: string | null;
  evaluations: Evaluation[];
  events: RiskEvent[];
};
export const grades = { NORMAL: "정상", WATCH: "관찰", WARNING: "경고", CRITICAL: "심각", UNKNOWN: "판정 불가" };
export const actions = { OPENED: "발생", ESCALATED: "등급 상승", DEESCALATED: "등급 하락", RESOLVED: "해제" };
export const reasons: Record<string, string> = {
  NO_AVAILABLE_DATA: "이용 가능한 관측값이 없습니다.",
  INCOMPLETE_WINDOW: "판정에 필요한 연속 관측값이 부족합니다.",
  STALE_INPUT: "마지막 관측이 신선도 기준을 넘었습니다.",
  UNUSABLE_INPUT: "계산에 사용할 수 없는 관측값이 포함되어 있습니다.",
  NON_POSITIVE_BASELINE: "기준값이 0 이하라서 상승률을 계산할 수 없습니다.",
  THRESHOLD_MET: "연속 관측값이 해당 등급의 임계값을 충족했습니다.",
  BELOW_THRESHOLD: "관찰 등급 이상의 지속 조건을 충족하지 않았습니다.",
  COMPONENT_UNKNOWN: "구성 규칙 중 판정할 수 없는 항목이 있습니다.",
  COMPONENT_MINIMUM: "두 개별 규칙이 함께 충족한 등급입니다.",
};
export const qualities: Record<string, string> = {
  VALIDATED: "검증됨", PROVISIONAL: "잠정", STALE: "갱신 지연", INVALID: "유효하지 않음", MISSING: "결측",
};
