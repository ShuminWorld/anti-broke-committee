import assert from "node:assert/strict";
import test from "node:test";
import { GET } from "../app/health/route.ts";

test("web health reports this process and forbids cached responses", async () => {
  const response = GET();
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert.deepEqual(await response.json(), { service: "web", status: "ok" });
});
