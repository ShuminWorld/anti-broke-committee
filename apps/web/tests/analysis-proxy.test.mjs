import assert from "node:assert/strict";
import test from "node:test";
import { GET, POST } from "../app/api/[...path]/route.ts";

const context = { params: Promise.resolve({ path: ["v1", "analysis", "correlation"] }) };
test("analysis proxy permits only the fixed POST route and forwards JSON and validation status", async () => {
  const original = globalThis.fetch;
  let calls = 0;
  globalThis.fetch = async (url, options) => {
    calls++;
    assert.equal(url.pathname, "/api/v1/analysis/correlation");
    assert.equal(options.method, "POST");
    assert.equal(options.headers["Content-Type"], "application/json");
    assert.deepEqual(JSON.parse(options.body), { mode: "strict" });
    return Response.json({ detail: "Invalid input" }, { status: 422 });
  };
  try {
    assert.equal((await GET(new Request("http://web/api/v1/analysis/correlation"), context)).status, 404);
    assert.equal((await POST(new Request("http://web/api/admin", { method: "POST", body: "{}" }), {
      params: Promise.resolve({path:["admin"]}),
    })).status, 404);
    assert.equal(calls, 0);
    const response = await POST(new Request("http://web/api/v1/analysis/correlation", {
      method: "POST", body: JSON.stringify({ mode: "strict" }),
    }), context);
    assert.equal(response.status, 422);
    assert.equal(response.headers.get("cache-control"), "no-store");
    assert.equal(calls, 1);
    assert.equal((await POST(new Request("http://web/api/v1/analysis/correlation", {
      method: "POST", body: "a".repeat(4097),
    }), context)).status, 413);
    assert.equal(calls, 1);
  } finally {
    globalThis.fetch = original;
  }
});
