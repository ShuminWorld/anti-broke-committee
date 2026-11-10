import assert from "node:assert/strict";
import test from "node:test";
import { GET } from "../app/api/[...path]/route.ts";

test("proxy bounds the read surface and preserves safe status without credentials", async () => {
  const original = globalThis.fetch;
  let called = false;
  globalThis.fetch = async (url, options) => {
    called = true;
    assert.equal(url.origin, "http://127.0.0.1:8000");
    assert.equal(url.pathname, "/api/v1/series/DFF");
    assert.equal(url.search, "?limit=2");
    assert.equal(options.cache, "no-store");
    assert.equal(options.headers, undefined);
    return Response.json({ detail: "Data store unavailable" }, { status: 503 });
  };
  try {
    const rejected = await GET(new Request("http://web/api/admin"), {
      params: Promise.resolve({ path: ["admin"] }),
    });
    assert.equal(rejected.status, 404);
    assert.equal(called, false);
    const response = await GET(new Request("http://web/api/v1/series/DFF?limit=2"), {
      params: Promise.resolve({ path: ["v1", "series", "DFF"] }),
    });
    assert.equal(response.status, 503);
    assert.equal(response.headers.get("cache-control"), "no-store");
    assert.deepEqual(await response.json(), { detail: "Data store unavailable" });
  } finally {
    globalThis.fetch = original;
  }
});

test("proxy turns upstream connectivity errors into a generic retryable response", async () => {
  const original = globalThis.fetch;
  globalThis.fetch = async () => { throw new Error("internal secret"); };
  try {
    const response = await GET(new Request("http://web/api/v1/overview"), {
      params: Promise.resolve({ path: ["v1", "overview"] }),
    });
    assert.equal(response.status, 503);
    assert.doesNotMatch(await response.text(), /secret/);
  } finally {
    globalThis.fetch = original;
  }
});
