// Opt-in live market UI verification with a separately installed Playwright.
const assert = require("node:assert/strict");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const base = process.env.ABC_WEB_URL || "http://127.0.0.1:3000";
const expected = { DGS10: "%", NASDAQCOM: "포인트", KOSPI: "포인트", GOLD_KRW: "원/g" };

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH });
  try {
    for (const width of [1440, 390]) {
      const page = await browser.newPage({ viewport: { width, height: 1100 } });
      await page.goto(base);
      const { items } = await (await page.request.get(base + "/api/v1/overview")).json();
      await page.waitForFunction(count => document.querySelectorAll(".metric").length === count, items.length);
      for (const [code, unit] of Object.entries(expected)) {
        console.log("Checking", width, code);
        const item = items.find(row => row.indicator.id === code);
        assert.ok(item?.latest?.value, code);
        const card = page.locator(".metric").filter({ has: page.getByRole("button", { name: new RegExp(code === "DGS10" ? "미국 10년물" : code === "NASDAQCOM" ? "나스닥" : code === "KOSPI" ? "코스피" : "국제 금") }) });
        assert.ok((await card.locator(".metric-value").innerText()).includes(unit), code);
        await page.getByLabel("국가", { exact: true }).selectOption(item.indicator.country);
        await page.getByLabel("지표", { exact: true }).selectOption(code);
        await page.waitForFunction(expected => document.querySelector(".chart-heading h3 .term-trigger")?.textContent === expected,
          await page.getByLabel("지표", { exact: true }).locator("option:checked").textContent());
        const canvas = page.locator("canvas");
        await canvas.waitFor();
        assert.ok((await canvas.getAttribute("aria-label")).includes(unit));
        await canvas.scrollIntoViewIfNeeded();
        const rect = await canvas.boundingBox();
        const dates = await page.locator('input[type="date"]').evaluateAll(inputs => inputs.map(input => input.value));
        const series = await (await page.request.get(base + "/api/v1/series/" + code +
          "?start=" + dates[0] + "&end=" + dates[1] + "&limit=1000")).json();
        const first = Date.parse(series.items[0].observation_date);
        const last = Date.parse(series.items.at(-1).observation_date);
        const observed = series.items.filter(row => row.value !== null).at(-1);
        const fraction = (Date.parse(observed.observation_date) - first) / (last - first || 1);
        const left = unit === "%" ? 44 : 76;
        await page.mouse.move(rect.x + left + fraction * (rect.width - left - 14), rect.y + rect.height / 2);
        const readout = page.locator(".chart-readout strong");
        await readout.waitFor();
        await page.waitForFunction(expected => document.querySelector(".chart-readout strong")?.textContent?.endsWith(expected), unit);
        if (code !== "DGS10") assert.ok(!(await readout.innerText()).includes("%"));
        if (code === "GOLD_KRW") assert.ok((await page.locator(".chart-caption").innerText()).includes("최초 수집일"));
      }
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      if (process.env.ABC_SCREENSHOTS) {
        await page.evaluate(() => window.scrollTo(0, 0));
        await page.screenshot({ path: process.env.ABC_SCREENSHOTS + "/abc-market-" + width + ".png", fullPage: true });
      }
      await page.close();
    }
  } finally {
    await browser.close();
  }
  console.log("Market UI passed rates/index/gold units, hover readouts and desktop/mobile layout.");
})().catch(error => { console.error(error); process.exitCode = 1; });
