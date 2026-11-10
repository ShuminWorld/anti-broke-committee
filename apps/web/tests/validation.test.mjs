import assert from "node:assert/strict";
import test from "node:test";
import { GET, POST } from "../app/api/[...path]/route.ts";
import { percent, periodError } from "../app/validation/data.ts";

test("validation distinguishes zero from undefined and requires a complete calendar month", () => {
  assert.equal(percent(0), "0%");
  assert.equal(percent(null), "산출 불가");
  assert.equal(periodError("2024-02-01", "2024-02-29", "2025-01-01"), "");
  assert.ok(periodError("2024-01-31", "2024-02-28", "2025-01-01"));
});

test("backtest proxy exposes run creation, history, and positive numeric run IDs", async t => {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    calls.push([url.pathname, options.method, url.search]);
    return Response.json({});
  });
  for (const [method, parts, status] of [
    ["GET", [], 200], ["POST", [], 200], ["GET", ["12"], 200], ["GET", ["0"], 404],
    ["GET", ["anything"], 404], ["POST", ["12"], 404], ["GET", ["12", "edit"], 404],
  ]) {
    const path = ["v1", "backtests", ...parts];
    const reply = await (method === "GET" ? GET : POST)(
      new Request("http://web/api/" + path.join("/") + "?limit=11", { method }),
      { params: Promise.resolve({ path }) },
    );
    assert.equal(reply.status, status);
  }
  assert.deepEqual(calls, [
    ["/api/v1/backtests", "GET", "?limit=11"], ["/api/v1/backtests", "POST", "?limit=11"],
    ["/api/v1/backtests/12", "GET", "?limit=11"],
  ]);
});
