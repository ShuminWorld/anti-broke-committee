import type { ReportRow } from "./export";

export type ReportSummary = {
  report_id: number; created_at: string; as_of: string; as_of_kst: string;
  algorithm_version: string; validation_status: string;
};
export type Report = ReportSummary & {
  rows: ReportRow[];
  snapshot: {
    overview: { items: {
      indicator: { id: string; name: string; country: string; unit: string; currency?: string | null; frequency: string; source: string; source_url: string; price_basis?: string };
      latest: { observation_date: string; value: string | null } | null;
      change: string | null; change_unit?: string; quality: string; freshness: string;
    }[] };
    risks: { evaluated_at: string; evaluations: { rule_id: string; label: string; status: string; quality: string }[] };
  };
};
export type Notifications = {
  enabled: boolean; configured: boolean; enrolled: boolean; daily_time: string; timezone: string;
  last_checked_at: string | null; last_error: string | null;
  deliveries: { id: number; kind: string; report_id: number | null; status: string;
    attempts: number; created_at: string; sent_at: string | null; error_code: string | null }[];
};
export const deliveryLabels: Record<string, string> = {
  PENDING: "대기", SENDING: "발송 중", SENT: "발송 완료", RETRY: "재시도 대기",
  FAILED: "실패", UNKNOWN: "수신 여부 확인 필요", CANCELLED: "취소",
};
