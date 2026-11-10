import assert from "node:assert/strict";
import test from "node:test";
import { buildPdf, wrapText } from "../app/reports/export.ts";
import { GET, POST } from "../app/api/[...path]/route.ts";

test("report text wrapping preserves every Korean character and newline", () => {
  const text = "한국 금리와 출처\n관측값 3.88%";
  const lines = wrapText(text, 5, value => [...value].length);
  assert.equal(lines.join(""), text.replaceAll("\n", ""));
  assert.ok(lines.every(line => [...line].length <= 5));
});

test("PDF embeds every page with valid byte offsets and exact stream lengths", () => {
  const jpeg = new Uint8Array([255, 216, 0, 128, 255, 217]);
  const output = buildPdf([{ jpeg, width: 1240, height: 1754 }, { jpeg, width: 1240, height: 1754 }]);
  const content = Buffer.from(output).toString("latin1");
  assert.ok(content.startsWith("%PDF-1.4"));
  assert.match(content, /\/Count 2/);
  assert.equal((content.match(/\/Subtype \/Image/g) || []).length, 2);
  const xref = Number(content.match(/startxref\n(\d+)/)[1]);
  assert.equal(content.slice(xref, xref + 4), "xref");
  const offsets = content.slice(xref).split("\n").slice(3, 11);
  offsets.forEach((entry, index) => {
    const offset = Number(entry.slice(0, 10));
    assert.ok(content.slice(offset).startsWith((index + 1) + " 0 obj"));
  });
  for (const match of content.matchAll(/\/Length (\d+) >>\nstream\n/g)) {
    const start = match.index + match[0].length;
    assert.match(content.slice(start + Number(match[1])), /^\n?endstream/);
  }
});

test("report downloads preserve binary data and only allow fixed export routes", async (t) => {
  const content = new Uint8Array([80, 75, 0, 255, 128]);
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    calls.push([url.pathname, options.method]);
    return new Response(content, { headers: {
      "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      "Content-Disposition": 'attachment; filename="report.xlsx"',
    } });
  });
  const route = ["v1", "reports", "3", "export", "xlsx"];
  const response = await GET(new Request("http://web/api/" + route.join("/")), { params: Promise.resolve({ path: route }) });
  assert.deepEqual(new Uint8Array(await response.arrayBuffer()), content);
  assert.match(response.headers.get("content-type"), /spreadsheetml/);
  assert.match(response.headers.get("content-disposition"), /report.xlsx/);
  for (const path of [["v1", "reports", "3", "export", "exe"], ["v1", "notifications", "send"]]) {
    const rejected = await POST(new Request("http://web/api/" + path.join("/"), { method: "POST" }), { params: Promise.resolve({ path }) });
    assert.equal(rejected.status, 404);
  }
  assert.deepEqual(calls, [["/api/v1/reports/3/export/xlsx", "GET"]]);
});
