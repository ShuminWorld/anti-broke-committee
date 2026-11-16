import assert from "node:assert/strict";
import test from "node:test";
import { chartSegments, displayValue, loadSeries, presetStart, unitLabel, changeUnitLabel } from "../app/data.ts";

test("market units retain index levels, gold weight and rate changes", () => {
  assert.equal(unitLabel("percent"), "%");
  assert.equal(changeUnitLabel("percent"), "%p");
  assert.equal(unitLabel("index"), "포인트");
  assert.equal(changeUnitLabel("index"), "포인트");
  assert.equal(unitLabel("krw_per_gram", "KRW"), "원/g");
  assert.equal(unitLabel("usd_per_troy_ounce", "USD"), "USD/트로이온스");
  assert.equal(displayValue("166789.168892", "krw_per_gram"), "166,789.17");
  assert.equal(displayValue("3.04400", "percent"), "3.04400");
});

const row = (date, value) => ({ observation_date: date, value });
test("chart breaks at missing observations and absent periods", () => {
  const rows = [
    row("2026-01-01", "1"),
    row("2026-01-02", null),
    row("2026-01-03", "2"),
    row("2026-01-05", "3"),
  ];
  assert.deepEqual(
    chartSegments(rows, "daily").map((segment) => segment.length),
    [1, 1, 1],
  );
  assert.deepEqual(
    chartSegments(
      [row("2025-12-01", "1"), row("2026-01-01", "2"), row("2026-03-01", "3")],
      "monthly",
    ).map((segment) => segment.length),
    [2, 1],
  );
});

test("business-day charts join Friday to Monday while retaining explicit and weekday gaps", () => {
  assert.deepEqual(chartSegments([
    row("2026-11-06", "100"), row("2026-11-09", "101"), row("2026-11-11", "102"),
  ], "daily", "business").map(segment => segment.length), [2, 1]);
  assert.deepEqual(chartSegments([
    row("2026-11-06", "100"), row("2026-11-09", null), row("2026-11-10", "102"),
  ], "daily", "business").map(segment => segment.length), [1, 1]);
  assert.deepEqual(chartSegments([row("2026-11-16", "200000")], "daily").map(segment => segment.length), [1]);
});
test("year presets preserve valid dates across leap years", () => {
  assert.equal(presetStart(1, "2024-02-29"), "2023-02-28");
  assert.equal(presetStart(null, "2026-11-10"), "2000-01-01");
});
test("pagination loads every page and retains decimal precision", async () => {
  const calls = [];
  const result = await loadSeries(
    "DFF",
    "2000-01-01",
    "2026-11-10",
    new AbortController().signal,
    async (url) => {
      calls.push(url);
      return new Response(
        JSON.stringify({
          indicator: { id: "DFF" },
          items: [
            row(
              calls.length === 1 ? "2000-01-01" : "2000-01-02",
              "3.9900000000001",
            ),
          ],
          has_more: calls.length === 1,
        }),
      );
    },
  );
  assert.equal(result.items.length, 2);
  assert.equal(result.items[0].value, "3.9900000000001");
  assert.match(calls[1], /offset=1/);
});
test("API failure and nonprogressing page do not return partial chart data", async () => {
  const signal = new AbortController().signal;
  await assert.rejects(
    loadSeries(
      "DFF",
      "2000-01-01",
      "2026-11-10",
      signal,
      async () => new Response("", { status: 503 }),
    ),
  );
  await assert.rejects(
    loadSeries(
      "DFF",
      "2000-01-01",
      "2026-11-10",
      signal,
      async () =>
        new Response(
          JSON.stringify({
            indicator: { id: "DFF" },
            items: [],
            has_more: true,
          }),
        ),
    ),
  );
});

test("pagination rejects duplicate boundary dates and reversed observations", async () => {
  for (const pages of [
    [
      [row("2000-01-01", "1"), row("2000-01-02", "2")],
      [row("2000-01-02", "2"), row("2000-01-03", "3")],
    ],
    [[row("2000-01-02", "2"), row("2000-01-01", "1")]],
    [[row("2000-01-02", "2")], [row("2000-01-01", "1")]],
  ]) {
    let index = 0;
    await assert.rejects(
      loadSeries(
        "DFF",
        "2000-01-01",
        "2026-11-10",
        new AbortController().signal,
        async () => {
          const items = pages[index++];
          return new Response(
            JSON.stringify({
              indicator: { id: "DFF" },
              items,
              has_more: index < pages.length,
            }),
          );
        },
      ),
      /순서가 변경되었거나 날짜가 유효하지 않습니다/,
    );
  }
});

test("pagination rejects a response for another series and invalid dates", async () => {
  for (const payload of [
    { indicator: { id: "IRSTCI01KRM156N" }, items: [], has_more: false },
    {
      indicator: { id: "DFF" },
      items: [row("2000-02-30", "1")],
      has_more: false,
    },
    {
      indicator: { id: "DFF" },
      items: [row("1999-12-31", "1")],
      has_more: false,
    },
  ]) {
    await assert.rejects(
      loadSeries(
        "DFF",
        "2000-01-01",
        "2026-11-10",
        new AbortController().signal,
        async () => new Response(JSON.stringify(payload)),
      ),
    );
  }
});
