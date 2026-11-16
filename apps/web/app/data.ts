export type Indicator = {
  id: string;
  country: string;
  name: string;
  unit: string;
  currency?: string | null;
  calendar?: "calendar" | "business";
  price_basis?: string | null;
  category?: string | null;
  frequency: "daily" | "monthly";
  institution: string;
  source: string;
  source_url: string;
  citation: string;
};
export type Observation = {
  observation_date: string;
  value: string | null;
  quality: string;
  retrieved_at: string;
  available_at: string;
  release_at: string | null;
  point_in_time_verified: boolean;
};
export type SeriesPage = {
  indicator: Indicator;
  items: Observation[];
  has_more: boolean;
  freshness: string;
  quality_summary: {
    missing_value_count: number;
    absent_period_count: number | null;
  };
};
export const names: Record<string, string> = {
  DGS10: "미국 10년물 국채 금리",
  NASDAQCOM: "나스닥 종합지수",
  KOSPI: "코스피 지수",
  GOLD_KRW: "국제 금 현물 환산가",
  DFF: "미국 실효 연방기금금리",
  IRSTCI01KRM156N: "한국 콜·은행간 금리",
  IRSTCI01JPM156N: "일본 콜·은행간 금리",
  IR3TIB01CNM156N: "중국 3개월 은행간 금리",
  ECBDFR: "유로존 ECB 예금금리",
};
export const countries: Record<string, string> = {
  US: "미국", KR: "한국", JP: "일본", CN: "중국", EA: "유로존", GLOBAL: "국제",
};
export function unitLabel(unit: string, currency?: string | null): string {
  if (unit === "percent") return "%";
  if (unit === "index") return "포인트";
  if (unit === "usd_per_troy_ounce") return "USD/트로이온스";
  if (unit === "krw_per_gram") return "원/g";
  return currency ? currency + " / " + unit : unit;
}
export function changeUnitLabel(unit: string, currency?: string | null): string {
  return unit === "percent" ? "%p" : unitLabel(unit, currency);
}
export function displayValue(value: string, unit: string): string {
  if (unit === "percent" || unit === "%") return value;
  const number = Number(value);
  return Number.isFinite(number)
    ? number.toLocaleString("ko-KR", { maximumFractionDigits: 2 })
    : value;
}
export const frequencies = { daily: "일별", monthly: "월별" };
export function presetStart(years: number | null, today: string): string {
  if (years === null) return "2000-01-01";
  const date = new Date(today + "T00:00:00Z");
  const month = date.getUTCMonth();
  date.setUTCFullYear(date.getUTCFullYear() - years);
  if (date.getUTCMonth() !== month) date.setUTCDate(0);
  return date.toISOString().slice(0, 10);
}
export function continuous(
  previous: string,
  current: string,
  frequency: string,
  calendar = "calendar",
) {
  const first = new Date(previous + "T00:00:00Z"),
    last = new Date(current + "T00:00:00Z");
  if (frequency === "monthly")
    return (
      (last.getUTCFullYear() - first.getUTCFullYear()) * 12 +
        last.getUTCMonth() -
        first.getUTCMonth() ===
      1
    );
  if (calendar === "business") {
    const expected = new Date(first);
    expected.setUTCDate(expected.getUTCDate() + 1);
    while ([0, 6].includes(expected.getUTCDay())) {
      expected.setUTCDate(expected.getUTCDate() + 1);
    }
    return last.getTime() === expected.getTime();
  }
  return last.getTime() - first.getTime() === 86400000;
}
export function chartSegments(
  rows: Observation[],
  frequency: string,
  calendar = "calendar",
): Observation[][] {
  const segments: Observation[][] = [];
  let segment: Observation[] = [];
  for (const row of rows) {
    if (row.value === null || !Number.isFinite(Number(row.value))) {
      if (segment.length) segments.push(segment);
      segment = [];
      continue;
    }
    if (
      segment.length &&
      !continuous(
        segment[segment.length - 1].observation_date,
        row.observation_date,
        frequency,
        calendar,
      )
    ) {
      segments.push(segment);
      segment = [];
    }
    segment.push(row);
  }
  if (segment.length) segments.push(segment);
  return segments;
}
export async function loadSeries(
  code: string,
  start: string,
  end: string,
  signal: AbortSignal,
  request: typeof fetch = fetch,
): Promise<SeriesPage> {
  let offset = 0;
  let previousDate = "";
  const items: Observation[] = [];
  while (offset < 100000) {
    const query = new URLSearchParams({
      start,
      end,
      limit: "1000",
      offset: String(offset),
    });
    const response = await request(
      `/api/v1/series/${encodeURIComponent(code)}?${query}`,
      { signal, cache: "no-store" },
    );
    if (!response.ok)
      throw new Error(
        "시계열을 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.",
      );
    const page = (await response.json()) as SeriesPage;
    if (
      !Array.isArray(page.items) ||
      page.indicator?.id !== code ||
      typeof page.has_more !== "boolean"
    )
      throw new Error("시계열 응답 형식을 확인할 수 없습니다.");
    for (const row of page.items) {
      const observed = row.observation_date;
      const timestamp = Date.parse(observed + "T00:00:00Z");
      if (
        typeof observed !== "string" ||
        !/^\d{4}-\d{2}-\d{2}$/.test(observed) ||
        !Number.isFinite(timestamp) ||
        new Date(timestamp).toISOString().slice(0, 10) !== observed ||
        observed < start ||
        observed > end ||
        observed <= previousDate
      ) {
        throw new Error(
          "조회 중 시계열 순서가 변경되었거나 날짜가 유효하지 않습니다. 다시 조회해 주세요.",
        );
      }
      previousDate = observed;
    }
    items.push(...page.items);
    if (!page.has_more) return { ...page, items };
    if (!page.items.length) throw new Error("시계열 페이지가 비어 있습니다.");
    offset += page.items.length;
  }
  throw new Error("조회 범위가 너무 큽니다. 기간을 줄여 주세요.");
}
export function kst(value: string | null) {
  if (!value) return "제공되지 않음";
  return (
    new Intl.DateTimeFormat("ko-KR", {
      timeZone: "Asia/Seoul",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    }).format(new Date(value)) + " KST"
  );
}
