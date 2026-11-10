// Requires a migrated, running local stack. No Telegram messages are sent.
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || "playwright");
const base = process.env.ABC_WEB_URL || "http://127.0.0.1:3000";
const output = process.env.ABC_SCREENSHOTS || "/tmp";

(async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1080 }, acceptDownloads: true });
    const errors = [];
    let submissions = 0;
    page.on("pageerror", error => errors.push(error.message));
    page.on("request", req => {
      if (req.method() === "POST" && req.url().endsWith("/api/v1/reports")) submissions++;
    });
    await page.goto(base);
    await page.getByRole("link", { name: "보고서", exact: true }).click();
    const create = page.getByRole("button", { name: "보고서 만들기", exact: true });
    await create.waitFor();
    assert.equal(submissions, 0);
    const pending = page.waitForResponse(r => r.url().endsWith("/api/v1/reports") && r.request().method() === "POST");
    await create.click();
    const response = await pending;
    assert.equal(response.status(), 200);
    const report = await response.json();
    assert.ok(report.report_id);
    const saved = await page.request.get(base + "/api/v1/reports/" + report.report_id);
    assert.deepEqual(await saved.json(), report);
    for (const [extension, name] of [["csv", "CSV"], ["xlsx", "XLSX"], ["json", "JSON"]]) {
      const request = await page.request.get(base + "/api/v1/reports/" + report.report_id + "/export/" + extension);
      assert.equal(request.status(), 200);
      assert.match(request.headers()["content-disposition"], /attachment/);
      const content = await request.body();
      await fs.writeFile(output + "/abc-m6." + extension, content);
      if (extension === "xlsx") assert.equal(content.subarray(0, 2).toString(), "PK");
      if (extension === "json") assert.equal(JSON.parse(content).report_id, report.report_id);
      await page.getByRole("link", { name: name + " 다운로드", exact: true }).waitFor();
    }
    await page.getByRole("button", { name: "이미지·PDF 준비", exact: true }).click();
    const pdfLink = page.getByRole("link", { name: "PDF 전체 다운로드", exact: true });
    await pdfLink.waitFor();
    const pdfPending = page.waitForEvent("download");
    await pdfLink.click();
    const pdf = await pdfPending;
    await pdf.saveAs(output + "/abc-m6.pdf");
    const bytes = await fs.readFile(output + "/abc-m6.pdf");
    assert.equal(bytes.subarray(0, 5).toString(), "%PDF-");
    const pngLinks = page.getByRole("link", { name: /^PNG 페이지 / });
    const count = await pngLinks.count();
    assert.ok(count >= 1);
    for (let index = 0; index < count; index++) {
      // Chromium throttles rapid consecutive downloads; mimic individual clicks.
      await page.waitForTimeout(250);
      const download = page.waitForEvent("download");
      await pngLinks.nth(index).click();
      await (await download).saveAs(output + "/abc-m6-page-" + (index + 1) + ".png");
    }
    await page.screenshot({ path: output + "/abc-m6-desktop.png", fullPage: true });
    await page.setViewportSize({ width: 390, height: 844 });
    await page.reload();
    await page.getByRole("button", { name: "보고서 #" + report.report_id + " 조회", exact: true }).click();
    await page.getByRole("link", { name: "JSON 다운로드", exact: true }).waitFor();
    assert.equal(await page.evaluate(() => document.body.scrollWidth <= innerWidth), true);
    await page.screenshot({ path: output + "/abc-m6-mobile.png", fullPage: true });
    await page.route("**/api/v1/reports?*", route => route.fulfill({ status: 503, body: "{}" }));
    await page.getByRole("button", { name: "새로고침", exact: true }).click();
    await page.getByRole("alert").filter({ hasText: "보고서 이력을 조회하지 못했습니다" }).waitFor();
    await page.unroute("**/api/v1/reports?*");
    await page.getByRole("button", { name: "새로고침", exact: true }).click();
    await page.getByRole("button", { name: "보고서 #" + report.report_id + " 조회", exact: true }).waitFor();
    assert.equal(submissions, 1);
    assert.deepEqual(errors, []);
    console.log("M6 browser passed", JSON.stringify({report_id: report.report_id, png_pages: count}));
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
