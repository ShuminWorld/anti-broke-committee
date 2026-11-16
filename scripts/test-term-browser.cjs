// Run against a deployed ABC web with a local Playwright installation.
const assert = require('node:assert/strict');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const base = process.env.ABC_WEB_URL || 'http://127.0.0.1:3000';

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 1100 } });
    await page.goto(base);
    await page.waitForSelector('.metric .term-trigger');
    const trigger = page.locator('.metric h2 .term-trigger').first();
    await trigger.hover();
    const tip = page.getByRole('dialog', { name: '용어 설명' });
    await tip.waitFor();
    assert.ok((await tip.innerText()).length > 20);
    assert.equal(await trigger.getAttribute('aria-describedby'), (await tip.getAttribute('id')) + '-description');
    await tip.hover();
    await page.waitForTimeout(250);
    assert.ok(await tip.isVisible());
    await page.keyboard.press('Escape');
    await tip.waitFor({ state: 'hidden' });
    await page.mouse.move(0, 0);
    await trigger.focus();
    await tip.waitFor();
    await page.keyboard.press('Tab');
    assert.ok(await tip.getByRole('link', { name: '자세히 보기 →' }).evaluate(element => element === document.activeElement));
    await page.keyboard.press('Escape');
    await tip.waitFor({ state: 'hidden' });
    assert.ok(await trigger.evaluate(element => element === document.activeElement));
    await trigger.blur();
    await trigger.focus();
    await page.keyboard.press('Shift+Tab');
    if (process.env.ABC_SCREENSHOTS) {
      await trigger.hover();
      await page.screenshot({ path: process.env.ABC_SCREENSHOTS + '/abc-term-desktop.png' });
    }
    for (const route of ['/correlation', '/risks', '/validation', '/operations', '/reports']) {
      console.log('Checking', route);
      await page.goto(base + route);
      if (route === '/reports') await page.getByRole('button', { name: /^보고서 #\d+ 조회$/ }).first().click();
      await page.waitForSelector('.term-trigger');
      await page.locator('.term-trigger').first().focus();
      await tip.waitFor();
      assert.ok((await tip.innerText()).length > 15, route);
      await page.keyboard.press('Escape');
      await tip.waitFor({ state: 'hidden' });
    }
    await page.close();

    const mobile = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
    await mobile.goto(base);
    await mobile.waitForSelector('.metric h2 .term-trigger');
    const terms = mobile.locator('.metric h2 .term-trigger');
    const summary = await (await mobile.request.get(base + '/api/v1/overview')).json();
    assert.equal(await terms.count(), summary.items.length);
    for (let index = 0; index < await terms.count(); index++) {
      const trigger = terms.nth(index);
      await trigger.tap();
      const popup = mobile.getByRole('dialog', { name: '용어 설명' });
      await popup.waitFor();
      const box = await popup.boundingBox();
      assert.ok(box && box.x >= 0 && box.x + box.width <= 391, JSON.stringify(box));
      assert.ok(box.y >= 0 && box.y + box.height <= 845, JSON.stringify(box));
      if (process.env.ABC_SCREENSHOTS && index === 0) {
        await mobile.screenshot({ path: process.env.ABC_SCREENSHOTS + '/abc-term-mobile.png' });
      }
      await mobile.locator('h1').tap();
      await popup.waitFor({ state: 'hidden' });
    }
    const first = terms.first();
    await first.tap();
    await mobile.getByRole('dialog', { name: '용어 설명' }).waitFor();
    await first.tap();
    await mobile.getByRole('dialog', { name: '용어 설명' }).waitFor({ state: 'hidden' });
    await first.tap();
    await mobile.getByRole('dialog', { name: '용어 설명' }).waitFor();
    await mobile.evaluate(() => window.scrollBy(0, 150));
    await mobile.getByRole('dialog', { name: '용어 설명' }).waitFor({ state: 'hidden' });
    assert.ok(await mobile.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await mobile.close();
  } finally {
    await browser.close();
  }
  console.log('Term explanations passed hover, keyboard, dismissal, all pages and mobile viewport checks.');
})().catch(error => { console.error(error); process.exitCode = 1; });
