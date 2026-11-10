// Uses the migrated local stack and M1 observations first collected in Nov 2026.
const assert = require("node:assert/strict");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const base = process.env.ABC_WEB_URL || "http://127.0.0.1:3000";
const screenshots = process.env.ABC_SCREENSHOTS || "/tmp";

(async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1040 } });
    const errors = [];
    let submissions = 0;
    const liveRisks = await (await page.request.get(base + "/api/v1/risks")).json();
    page.on("pageerror", error => errors.push(error.message));
    page.on("request", req => {
      if (req.method() === "POST" && req.url().endsWith("/api/v1/backtests")) submissions++;
    });
    await page.goto(base);
    await page.getByRole("link", { name: "역사적 검증", exact: true }).click();
    const run = page.getByRole("button", { name: "백테스트 실행", exact: true });
    await run.waitFor();
    assert.equal(submissions, 0);
    await page.getByLabel("시작일", { exact: true }).fill("2000-01-01");
    await page.getByLabel("종료일", { exact: true }).fill("2025-12-31");
    async function execute(mode) {
      await page.getByRole("combobox", { name: /검증 모드/ }).selectOption(mode);
      const pending = page.waitForResponse(response => response.request().method() === "POST" &&
        response.url().endsWith("/api/v1/backtests"));
      await run.click();
      const response = await pending;
      assert.ok(response.ok(), await response.text());
      const data = await response.json();
      await page.getByRole("heading", { name: "실행 #" + data.run_id + " 결과", exact: true }).waitFor();
      assert.equal(data.result.point_in_time_verified, false);
      const saved = await page.request.get(base + "/api/v1/backtests/" + data.run_id);
      assert.deepEqual(await saved.json(), data);
      return data;
    }
    const strict = await execute("strict");
    assert.equal(strict.result.status, "UNKNOWN");
    assert.ok(strict.result.splits.every(split => split.eligible_months === 0));
    const retro = await execute("retrospective");
    assert.equal(retro.result.status, "OK");
    assert.deepEqual(retro.result.splits.map(split => split.name), ["train", "validation", "test"]);
    for (const split of retro.result.splits) {
      assert.ok(split.eligible_months > 0);
      for (const metrics of [split.metrics, split.baseline]) {
        assert.equal(metrics.alerts, metrics.hits + metrics.false_alarms);
        assert.equal(metrics.events, metrics.hits + metrics.misses);
        for (const key of ["precision", "recall", "false_alarm_rate"]) {
          assert.ok(metrics[key] === null || (metrics[key] >= 0 && metrics[key] <= 1));
        }
      }
    }
    await page.screenshot({ path: screenshots + "/abc-m5-desktop.png", fullPage: true });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.reload();
    await page.getByRole("button", { name: "실행 #" + retro.run_id + " 조회", exact: true }).click();
    await page.getByRole("heading", { name: "실행 #" + retro.run_id + " 결과", exact: true }).waitFor();
    assert.equal(await page.evaluate(() => document.body.scrollWidth <= innerWidth), true);
    await page.screenshot({ path: screenshots + "/abc-m5-mobile.png", fullPage: true });
    await page.getByRole("button", { name: "실행 #" + strict.run_id + " 조회", exact: true }).click();
    await page.getByRole("heading", { name: "실행 #" + strict.run_id + " 결과", exact: true }).waitFor();
    await page.route("**/api/v1/backtests?*", route => route.fulfill({ status: 503, body: "{}" }));
    const refresh = page.getByRole("button", { name: "새로고침", exact: true });
    await refresh.click();
    await page.getByRole("alert").filter({ hasText: "실행 이력을 조회하지 못했습니다" }).waitFor();
    await page.unroute("**/api/v1/backtests?*");
    await refresh.click();
    await page.getByRole("button", { name: "실행 #" + retro.run_id + " 조회", exact: true }).waitFor();
    assert.equal(submissions, 2);
    const risksAfterBacktests = await (await page.request.get(base + "/api/v1/risks")).json();
    assert.deepEqual(risksAfterBacktests, liveRisks);
    assert.deepEqual(errors, []);
    console.log("M5 browser passed", JSON.stringify(retro.result.splits.map(s => ({
      name: s.name, eligible_months: s.eligible_months, metrics: s.metrics
    }))));
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
