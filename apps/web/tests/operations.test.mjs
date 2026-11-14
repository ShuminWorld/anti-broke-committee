import assert from "node:assert/strict";
import test from "node:test";
import { loadOperations } from "../app/operations/data.ts";

test("operations snapshot uses uncached read-only API and preserves missing observations", async (t) => {
  const snapshot = { checked_at: "2026-11-14T01:30:00Z", jobs: [],
    indicators: [{ id: "DFF", observation_date: null, lag_days: null, freshness: "MISSING" }],
    backup: { status: "UNKNOWN", replica_verified: false, restore_verified: false } };
  t.mock.method(globalThis, "fetch", async (url, options) => {
    assert.equal(url.pathname, "/api/v1/operations");
    assert.equal(options.cache, "no-store");
    return Response.json(snapshot);
  });
  assert.deepEqual(await loadOperations(), snapshot);
});

test("operations page can show an unavailable state after upstream failure", async (t) => {
  const upstream = t.mock.method(globalThis, "fetch", async () => new Response(null, { status: 503 }));
  assert.equal(await loadOperations(), null);
  upstream.mock.mockImplementation(async () => Response.json({}));
  assert.equal(await loadOperations(), null);
});
