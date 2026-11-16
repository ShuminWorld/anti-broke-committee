// Set PLAYWRIGHT_MODULE to a local Playwright installation, and ABC_WEB_URL for a test stack.
const assert = require("node:assert/strict");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const base = process.env.ABC_WEB_URL || "http://127.0.0.1:3000";

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH });
  try {
    for (const width of [1440, 390]) {
      const page = await browser.newPage({ viewport: { width, height: 1000 } });
      await page.goto(base);
      const selector = page.getByLabel("국가", { exact: true });
      const summary = await (await page.request.get(base + "/api/v1/overview")).json();
      await page.waitForFunction(count => document.querySelectorAll(".metric").length === count, summary.items.length);
      const options = await selector.locator("option").evaluateAll(items => items.map(item => item.value));
      assert.deepEqual(new Set(options), new Set(summary.items.map(item => item.indicator.country)));
      for (const { indicator, latest } of summary.items) {
        await selector.selectOption(indicator.country);
        await page.getByLabel("지표", { exact: true }).selectOption(indicator.id);
        assert.equal(await page.getByLabel("지표", { exact: true }).inputValue(), indicator.id);
        const source = page.locator(".provenance a");
        await page.waitForFunction(url => document.querySelector(".provenance a")?.href === url, indicator.source_url);
        assert.equal(await source.getAttribute("href"), indicator.source_url);
        const cadence = indicator.frequency === "daily" ? "일별" : "월별";
        assert.match(await page.locator(".provenance dl").innerText(), new RegExp(cadence));
        assert.ok(latest?.observation_date, indicator.id + " has no observations");
        await page.getByRole("button", { name: "전체", exact: true }).click();
        await page.waitForFunction(expected => document.querySelector(".chart-heading h3")?.textContent === expected,
          await page.getByLabel("지표", { exact: true }).locator("option:checked").textContent());
        assert.ok(await page.locator("canvas").isVisible());
      }
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      if (process.env.ABC_SCREENSHOTS) {
        await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
        await page.screenshot({ path: process.env.ABC_SCREENSHOTS + "/abc-m8-" + width + ".png" });
      }
      await page.goto(base + "/operations");
      for (const { indicator } of summary.items) {
        assert.equal(await page.getByText("bash scripts/run-job.sh collect:" + indicator.id, {exact: true}).count(), 1);
      }
      await page.close();
    }
  } finally {
    await browser.close();
  }
  console.log("M8 dashboard passed on desktop and mobile for five economies and collection jobs.");
})().catch(error => { console.error(error); process.exitCode = 1; });
