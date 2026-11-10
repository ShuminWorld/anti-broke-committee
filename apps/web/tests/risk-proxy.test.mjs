import assert from "node:assert/strict";
import test from "node:test";
import { GET, POST } from "../app/api/[...path]/route.ts";

test("risk reads and evaluations forward only the fixed route and method", async (t) => {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    calls.push([url.pathname, options.method]);
    return Response.json({ evaluations: [], events: [] });
  });
  for (const [method, path, status] of [
    ["GET", ["v1", "risks"], 200],
    ["POST", ["v1", "risks", "evaluate"], 200],
    ["GET", ["v1", "risks", "evaluate"], 404],
    ["POST", ["v1", "risks"], 404],
    ["POST", ["v1", "risks", "edit"], 404],
  ]) {
    const response = await (method === "GET" ? GET : POST)(
      new Request("http://web/api/" + path.join("/"), { method }),
      { params: Promise.resolve({ path }) },
    );
    assert.equal(response.status, status);
    if (status === 200) assert.equal(response.headers.get("Cache-Control"), "no-store");
  }
  assert.deepEqual(calls, [["/api/v1/risks", "GET"], ["/api/v1/risks/evaluate", "POST"]]);
});
