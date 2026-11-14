interface Job {
  id: string;
  status: string;
  last_success_at: string | null;
  last_failure_at: string | null;
  error_code: string | null;
}

interface Indicator {
  id: string;
  observation_date: string | null;
  lag_days: number | null;
  stale_after_days: number;
  freshness: string;
}

export interface Operations {
  checked_at: string;
  jobs: Job[];
  indicators: Indicator[];
  backup: Omit<Job, "id"> & {
    started_at: string | null;
    finished_at: string | null;
    replica_verified: boolean;
    restore_verified: boolean;
  };
}

export const jobNames: Record<string, string> = {
  "collect:DFF": "미국 금리 수집",
  "collect:IRSTCI01KRM156N": "한국 금리 수집",
  analysis: "상관관계 분석", risk: "위험 평가", backtest: "역사적 검증",
  report: "보고서 생성", telegram: "텔레그램 발송",
};

export const states: Record<string, string> = {
  SUCCESS: "성공", FAILED: "실패", UNKNOWN: "확인 불가", RUNNING: "실행 중",
  PENDING: "대기", RETRY: "재시도 대기", SENDING: "발송 중", CANCELLED: "취소",
  MISSING: "관측 없음", STALE: "지연", CURRENT: "기준 이내",
};

export async function loadOperations(): Promise<Operations | null> {
  try {
    const url = new URL("/api/v1/operations", process.env.API_INTERNAL_URL || "http://127.0.0.1:8000");
    const response = await fetch(url, { cache: "no-store", signal: AbortSignal.timeout(10000) });
    if (!response.ok) return null;
    const data = await response.json();
    if (!Array.isArray(data.jobs) || !Array.isArray(data.indicators) || !data.backup ||
        !Number.isFinite(Date.parse(data.checked_at))) return null;
    return data;
  } catch {
    return null;
  }
}
