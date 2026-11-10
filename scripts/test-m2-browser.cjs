// Install Playwright separately, then set PLAYWRIGHT_MODULE to its module path.
const assert = require("node:assert/strict");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const base = process.env.ABC_WEB_URL || "http://127.0.0.1:3000";
const screenshots = process.env.ABC_SCREENSHOTS || "/tmp";
(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1100 } });
    const failures = [];
    page.on("pageerror", error => failures.push(error.message));
    await page.goto(base);
    await page.getByRole("heading", { name: "미국 실효 연방기금금리", exact: true }).first().waitFor();
    await page.locator("canvas").waitFor();
    await page.getByRole("button", { name: "전체", exact: true }).click();
    await page.getByText(/관측 [0-9,]+건 · 결측 [0-9,]+건/).waitFor();
    assert.match(await page.locator(".period-bar").innerText(), /관측 [0-9]{1,3},[0-9]{3}건/);
    assert.equal(await page.locator("body").evaluate(e => e.scrollWidth <= innerWidth), true);
    await page.screenshot({ path: screenshots + "/abc-m2-desktop.png", fullPage: true });
    await page.getByLabel("국가", { exact: true }).selectOption("KR");
    await page.waitForFunction(() => document.querySelector(".chart-heading h3")?.textContent?.includes("한국"));
    assert.equal(await page.getByLabel("지표", { exact: true }).inputValue(), "IRSTCI01KRM156N");
    await page.getByText("관측값 확인", { exact: false }).click();
    const summary = await (await page.request.get(base + "/api/v1/overview")).json();
    const korea = summary.items.find(item => item.indicator.country === "KR");
    await page.getByRole("cell", { name: korea.latest.value, exact: true }).waitFor();
    await page.getByRole("button", { name: "다음", exact: true }).click();
    await page.getByText(/^2 \/ [0-9]+$/).waitFor();
    await page.getByLabel("시작일", { exact: true }).fill("2026-11-01");
    await page.getByText("선택한 기간에 수집된 관측값이 없습니다.", { exact: true }).waitFor();
    await page.getByLabel("종료일", { exact: true }).fill("2026-01-01");
    await page.locator(".notice.error").waitFor();
    await page.getByRole("button", { name: "1년", exact: true }).click();
    await page.locator("canvas").waitFor();
    await page.route("**/api/v1/series/**", route => route.fulfill({ status: 503, contentType: "application/json", body: '{"detail":"unavailable"}' }));
    await page.getByRole("button", { name: "5년", exact: true }).click();
    await page.getByRole("button", { name: "다시 조회", exact: true }).waitFor();
    await page.unroute("**/api/v1/series/**");
    await page.getByRole("button", { name: "다시 조회", exact: true }).click();
    await page.locator("canvas").waitFor();
    const mobile = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2 });
    await mobile.goto(base);
    await mobile.locator("canvas").waitFor();
    assert.equal(await mobile.locator("body").evaluate(e => e.scrollWidth <= innerWidth), true);
    await mobile.getByLabel("국가", { exact: true }).selectOption("KR");
    await mobile.locator("canvas").waitFor();
    await mobile.screenshot({ path: screenshots + "/abc-m2-mobile.png", fullPage: true });
    await mobile.getByText("관측값 확인", { exact: false }).click();
    assert.equal(await mobile.locator("body").evaluate(e => e.scrollWidth <= innerWidth), true);
    assert.deepEqual(failures, []);
    console.log("M2 browser passed: desktop/mobile, US/KR, all-page history, dates, empty, error/retry, exact table and no overflow.");
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
