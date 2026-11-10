import type { Indicator } from "../data";

export type Parameters = {
  x_id: string;
  y_id: string;
  start: string;
  end: string;
  mode: "strict" | "retrospective";
  transform: "level" | "difference" | "pct_change" | "zscore";
  window: number;
  max_lag: number;
};
export type Pair = { month: string; x: number; y: number };
export type Rolling = {
  month: string;
  n: number;
  pearson: number | null;
  spearman: number | null;
  reason: string | null;
};
export type Analysis = {
  run_id: number;
  algorithm_version: string;
  parameters: Parameters;
  x_indicator: Indicator;
  y_indicator: Indicator;
  status: "OK" | "UNKNOWN";
  reason: string | null;
  point_in_time_verified: boolean;
  sample_count: number;
  used_start: string | null;
  used_end: string | null;
  pearson: number | null;
  spearman: number | null;
  pairs: Pair[];
  rolling: Rolling[];
  lags: {
    lag: number;
    n: number;
    pearson: number | null;
    spearman: number | null;
    reason: string | null;
  }[];
  warnings: string[];
  input_revision_ids: number[];
};
export const transformNames = {
  level: "원본값",
  difference: "전월 차이",
  pct_change: "전월 변화율",
  zscore: "누적 표준화",
};
export const units = {
  level: "%",
  difference: "퍼센트포인트",
  pct_change: "%",
  zscore: "표준편차",
};
export function coefficient(value: number | null) {
  return value === null ? "판정 불가" : value.toFixed(4);
}
export function adjacentMonth(previous: string, current: string) {
  const first = new Date(previous + "T00:00:00Z");
  const last = new Date(current + "T00:00:00Z");
  return (
    (last.getUTCFullYear() - first.getUTCFullYear()) * 12 +
      last.getUTCMonth() -
      first.getUTCMonth() ===
    1
  );
}
export function monthlySegments<
  T extends { month: string; value: number | null },
>(rows: T[]) {
  const segments: T[][] = [];
  let segment: T[] = [];
  for (const row of rows) {
    if (row.value === null || !Number.isFinite(row.value)) {
      if (segment.length) segments.push(segment);
      segment = [];
      continue;
    }
    if (
      segment.length &&
      !adjacentMonth(segment[segment.length - 1].month, row.month)
    ) {
      segments.push(segment);
      segment = [];
    }
    segment.push(row);
  }
  if (segment.length) segments.push(segment);
  return segments;
}
export function validateParameters(parameters: Parameters, today: string) {
  if (parameters.x_id === parameters.y_id)
    return "서로 다른 두 지표를 선택해 주세요.";
  if (
    !parameters.start ||
    !parameters.end ||
    parameters.start < "2000-01-01" ||
    parameters.start > parameters.end ||
    parameters.end > today
  )
    return "2000-01-01부터 오늘까지 유효한 기간을 선택해 주세요.";
  if (
    !Number.isInteger(parameters.window) ||
    parameters.window < 3 ||
    parameters.window > 60
  )
    return "이동 창은 3~60개월로 입력해 주세요.";
  if (
    !Number.isInteger(parameters.max_lag) ||
    parameters.max_lag < 0 ||
    parameters.max_lag > 12
  )
    return "시차 범위는 0~12개월로 입력해 주세요.";
  return null;
}
