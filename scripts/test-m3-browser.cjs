// Requires the seeded M1 database and an already running M3 web/API.
const assert = require("node:assert/strict");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const base = process.env.ABC_WEB_URL || "http://127.0.0.1:3000";
const screenshots = process.env.ABC_SCREENSHOTS || "/tmp";
(async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1100 } });
    const errors = [];
    let posts = 0;
    page.on("pageerror", error => errors.push(error.message));
    page.on("request", request => {
      if (request.method() === "POST" && request.url().includes("/analysis/correlation")) posts++;
    });
    await page.goto(base + "/correlation");
    await page.getByRole("heading", { name: "지표 사이의 관계", exact: true }).waitFor();
    assert.equal(posts, 0);
    async function execute(target) {
      const pending = target.waitForResponse(response =>
        response.request().method() === "POST" &&
        response.url().includes("/api/v1/analysis/correlation"));
      await target.getByRole("button", { name: "분석 실행", exact: true }).click();
      const response = await pending;
      assert.equal(response.status(), 200);
      const result = await response.json();
      await target.locator(".lab-executed").filter({hasText: "#" + result.run_id}).waitFor();
      return result;
    }
    const strict = await execute(page);
    assert.equal(strict.status, "UNKNOWN");
    assert.equal(strict.sample_count, 0);
    await page.getByText(/판정 불가 · 유효한 관측 쌍/).waitFor();
    await page.getByLabel("데이터 결합", { exact: true }).selectOption("retrospective");
    await page.getByText(/입력 조건이 변경되었습니다/).waitFor();
    const retrospective = await execute(page);
    assert.equal(retrospective.status, "OK");
    assert.ok(retrospective.sample_count >= 300);
    assert.equal(retrospective.point_in_time_verified, false);
    assert.equal(await page.locator(".lab-plot canvas").count(), 3);
    const plot = page.locator(".lab-plot canvas").first();
    const originalPlot = await plot.evaluate(canvas => canvas.toDataURL());
    await plot.hover({position:{x:180,y:100}});
    await page.waitForFunction(() => document.querySelector(".lab-readout")?.textContent?.includes("X "));
    await page.waitForFunction(original =>
      document.querySelector(".lab-plot canvas").toDataURL() !== original, originalPlot);
    await page.mouse.move(0, 0);
    await page.waitForFunction(original =>
      document.querySelector(".lab-plot canvas").toDataURL() === original, originalPlot);
    assert.equal(await page.locator("body").evaluate(e => e.scrollWidth <= innerWidth), true);
    await page.screenshot({ path: screenshots + "/abc-m3-desktop.png", fullPage: true });
    await page.getByText("분석 관측값", { exact: false }).click();
    assert.ok(await page.locator(".lab-results details").first().locator("tbody tr").count() > 0);
    await page.getByLabel("값의 변환", { exact: true }).selectOption("level");
    await page.getByLabel("시차 범위 (±개월)", { exact: true }).fill("2");
    const level = await execute(page);
    assert.equal(level.lags.length, 5);
    assert.equal(level.parameters.transform, "level");
    await page.getByLabel("지표 Y", { exact: true }).selectOption("DFF");
    assert.equal(await page.getByRole("button", {name:"분석 실행",exact:true}).isDisabled(), true);
    await page.getByLabel("지표 Y", { exact: true }).selectOption("IRSTCI01KRM156N");
    await page.route("**/api/v1/analysis/correlation", route =>
      route.fulfill({status:503, contentType:"application/json",body:'{"detail":"unavailable"}'}));
    await page.getByRole("button", {name:"분석 실행",exact:true}).click();
    await page.getByRole("alert").filter({hasText:"분석 서비스"}).waitFor();
    assert.equal(await page.locator(".lab-results").count(), 0);
    await page.unroute("**/api/v1/analysis/correlation");
    await execute(page);
    const mobile = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile:true, hasTouch:true, deviceScaleFactor:2 });
    mobile.on("pageerror", error => errors.push(error.message));
    await mobile.goto(base + "/correlation");
    await mobile.getByLabel("데이터 결합", { exact: true }).selectOption("retrospective");
    await execute(mobile);
    assert.equal(await mobile.locator(".lab-plot canvas").count(), 3);
    assert.equal(await mobile.locator("body").evaluate(e => e.scrollWidth <= innerWidth), true);
    await mobile.screenshot({ path: screenshots + "/abc-m3-mobile.png", fullPage: true });
    assert.deepEqual(errors, []);
    console.log("M3 browser passed: explicit execution, strict UNKNOWN, retrospective results, charts, conditions, tables, error/retry and mobile.");
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
