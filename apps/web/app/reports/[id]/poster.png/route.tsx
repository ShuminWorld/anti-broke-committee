import { readFile } from "node:fs/promises";
import path from "node:path";
import { ImageResponse } from "next/og";
import { countries, names } from "../../../data";
import { grades, qualities, type Grade } from "../../../risks/data";
import type { Report } from "../../data";

const ink = "#242820";
const muted = "#565b50";
const accent = "#923c2e";
const line = "2px solid #c6c1ad";
const column = { display: "flex", flexDirection: "column" } as const;
const spread = { display: "flex", justifyContent: "space-between" } as const;
const kst = new Intl.DateTimeFormat("sv-SE", {
  timeZone: "Asia/Seoul", dateStyle: "short", timeStyle: "short",
});

function Poster({ report }: { report: Report }) {
  const { overview, risks } = report.snapshot;
  return <div style={{ ...column, width: "100%", height: "100%", padding: "54px 60px",
    backgroundColor: "#f6f2e6", color: ink, fontFamily: "Poster", fontSize: 26 }}>
    <div style={{ ...spread, borderBottom: "5px solid #242820", paddingBottom: 18 }}>
      <span>파산방지위원회</span><span style={{ color: muted }}>ABC  /  ECONOMIC PAPER</span>
    </div>
    <div style={{ ...column, padding: "42px 0 36px" }}>
      <span style={{ color: accent, fontSize: 25 }}>{`경제 브리핑  /  제 ${report.report_id}호`}</span>
      <span style={{ fontSize: 74, letterSpacing: -4 }}>{overview.items.length === 2 ? "한·미 금리 브리핑" : "주요 경제권 금리 브리핑"}</span>
      <span style={{ color: muted }}>{`기준 시각  ${kst.format(new Date(report.as_of))} KST`}</span>
    </div>
    {overview.items.map(item => {
      const { id, country, frequency, source } = item.indicator;
      const valid = item.latest?.value != null && !["MISSING", "INVALID"].includes(item.quality);
      const value = valid ? item.latest?.value : null;
      const change = valid ? item.change : null;
      const quality = qualities[item?.quality ?? "MISSING"] ?? "미확인";
      const stale = item?.freshness === "STALE" && item.quality !== "STALE" ? " · 갱신 지연" : "";
      return <div key={id} style={{ ...column, borderTop: line, padding: "18px 0 20px" }}>
        <div style={{ ...spread, alignItems: "center" }}>
          <span style={{ fontSize: 33 }}>{names[id] ?? item.indicator.name}</span>
          <span style={{ fontSize: 23, color: muted }}>{countries[country] ?? country} · {frequency === "daily" ? "일별" : "월별"}</span>
        </div>
        <div style={{ ...spread, alignItems: "baseline" }}>
          <span style={{ fontSize: 69, letterSpacing: -3 }}>{value == null ? "자료 없음" : Number(value) + "%"}</span>
          <span style={{ color: muted }}>{change == null ? "직전 관측 대비 산출 불가" : "직전 관측 대비  " + (Number(change) > 0 ? "+" : "") + Number(change) + "%p"}</span>
        </div>
        <div style={{ ...spread, color: muted, fontSize: 24 }}>
          <span>{`관측일  ${item.latest?.observation_date ?? "미상"}  ·  ${quality}${stale}`}</span>
          <span>{source} / {id}</span>
        </div>
      </div>;
    })}
    <div style={{ ...column, borderTop: "4px solid #242820", paddingTop: 18 }}>
      <div style={{ ...spread, alignItems: "center", marginBottom: 12 }}>
        <span style={{ fontSize: 36 }}>한·미 위험 신호</span>
        <span style={{ fontSize: 23, color: accent }}>{`규칙 기반 · ${report.validation_status === "EXPERIMENTAL" ? "실험 단계" : report.validation_status}`}</span>
      </div>
      {risks.evaluations.map(rule => <div key={rule.rule_id}
        style={{ ...spread, padding: "9px 0", borderBottom: line }}>
        <span>{rule.label}</span><span style={{ color: rule.status === "NORMAL" ? ink : accent }}>
          {`${grades[rule.status as Grade] ?? "판정 불가"} · ${qualities[rule.quality] ?? "미확인"}`}
        </span>
      </div>)}
      {risks.evaluations.length === 0 && <span>판정 자료 없음</span>}
    </div>
    <div style={{ ...column, marginTop: "auto", fontSize: 22, color: muted }}>
      <span>각 금리는 관측 주기가 다릅니다. 변화량 단위는 퍼센트포인트(%p)입니다.</span>
    </div>
  </div>;
}

export async function GET(request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  if (!/^[1-9]\d{0,18}$/.test(id)) return new Response(null, { status: 404 });
  const url = new URL("/api/v1/reports/" + id, process.env.API_INTERNAL_URL || "http://127.0.0.1:8000");
  try {
    const response = await fetch(url, { cache: "no-store",
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(15000)]) });
    if (!response.ok) return new Response(null, { status: response.status });
    const report: Report = await response.json();
    const font = await readFile(path.join(process.cwd(), "fonts", "poster.ttf"));
    const height = 1190 + 224 * Math.max(0, report.snapshot.overview.items.length - 2);
    const image = new ImageResponse(<Poster report={report} />, { width: 1000, height,
      fonts: [{ name: "Poster", data: font.buffer.slice(font.byteOffset, font.byteOffset + font.byteLength) as ArrayBuffer }] });
    return new Response(await image.arrayBuffer(), { headers: {
      "Content-Type": "image/png", "Cache-Control": "no-store",
      "Content-Disposition": 'attachment; filename="abc-briefing-' + id + '.png"',
    } });
  } catch {
    return new Response(null, { status: 503 });
  }
}
