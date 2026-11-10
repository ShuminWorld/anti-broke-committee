// Run against a migrated local Compose stack. Evaluations use the existing observations.
const assert = require("node:assert/strict");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const base = process.env.ABC_WEB_URL || "http://127.0.0.1:3000";
const output = process.env.ABC_SCREENSHOTS || "/tmp";

(async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
    const errors = [];
    let writes = 0;
    page.on("pageerror", error => errors.push(error.message));
    page.on("request", req => {
      if (req.method() === "POST" && req.url().endsWith("/risks/evaluate")) writes++;
    });
    await page.goto(base);
    await page.getByRole("link", { name: "위험 모니터" }).click();
    const evaluate = page.getByRole("button", { name: "현재 데이터 평가" });
    await evaluate.waitFor();
    assert.equal(writes, 0);
    const pending = page.waitForResponse(r => r.url().endsWith("/api/v1/risks/evaluate"));
    await evaluate.click();
    const response = await pending;
    assert.equal(response.status(), 200);
    const result = await response.json();
    assert.equal(result.evaluations.length, 3);
    assert.equal(result.evaluations.filter(item => item.kind === "composite").length, 1);
    for (const item of result.evaluations) {
      assert.equal(item.validation_status, "EXPERIMENTAL");
      assert.equal(item.urgent_alert_eligible, false);
      await page.getByText(item.label, { exact: true }).first().waitFor();
    }
    const saved = await page.request.get(base + "/api/v1/risks");
    assert.deepEqual(await saved.json(), result);
    await page.screenshot({ path: output + "/abc-m4-desktop.png", fullPage: true });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.reload();
    await page.getByText(result.evaluations[0].label, { exact: true }).first().waitFor();
    for (const item of result.evaluations.filter(item => item.kind === "single")) {
      const card = page.locator(".risk-rule").filter({ has: page.getByRole("heading", { name: item.label }) });
      await card.getByText("판정 근거 보기", { exact: true }).click();
      const source = card.getByRole("link", { name: /FRED/ });
      assert.equal(await source.getAttribute("href"), "https://fred.stlouisfed.org/series/" + item.parameters.indicator_id);
    }
    assert.equal(await page.evaluate(() => document.body.scrollWidth <= innerWidth), true);
    await page.screenshot({ path: output + "/abc-m4-mobile.png", fullPage: true });
    // Reproduce an unknown evaluation while an earlier warning is still open.
    const snapshot = structuredClone(result);
    const first = snapshot.evaluations[0];
    Object.assign(first, { status: "UNKNOWN", quality: "STALE", reason: "STALE_INPUT" });
    snapshot.events = [{
      id: 91, rule_id: first.rule_id, version: first.version, status: "WARNING",
      peak_status: "WARNING", opened_at: result.evaluated_at, last_seen_at: result.evaluated_at,
      closed_at: null, transitions: [{ at: result.evaluated_at, status: "WARNING", action: "OPENED" }],
    }];
    await page.route("**/api/v1/risks", route => route.fulfill({ status: 503, body: "{}" }));
    await page.reload();
    await page.getByRole("alert").filter({ hasText: "저장된 평가" }).waitFor();
    await page.unroute("**/api/v1/risks");
    await page.route("**/api/v1/risks", route => route.fulfill({ json: snapshot }));
    await page.getByRole("button", { name: "저장된 결과 다시 조회" }).click();
    await page.locator('[data-grade="UNKNOWN"]').first().waitFor();
    await page.locator(".risk-event summary").filter({ hasText: "진행 중" }).click();
    await page.locator(".risk-event li").filter({ hasText: "경고" }).waitFor();
    assert.equal(writes, 1);
    assert.deepEqual(errors, []);
    console.log("M4 browser passed", result.evaluations.map(item => [item.rule_id, item.status, item.quality]));
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
