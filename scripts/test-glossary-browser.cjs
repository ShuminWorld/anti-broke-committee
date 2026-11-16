// Run against a deployed ABC web using the same Playwright setup as test-term-browser.cjs.
const assert = require('node:assert/strict');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const base = process.env.ABC_WEB_URL || 'http://127.0.0.1:3000';

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH });
  try {
    for (const width of [1440, 390]) {
      const page = await browser.newPage({
        viewport: { width, height: 1000 }, isMobile: width === 390, hasTouch: width === 390,
      });
      await page.goto(base);
      const term = page.locator('.metric h2 .term-trigger').first();
      await term.waitFor();
      if (width === 390) await term.tap();
      else await term.hover();
      const panel = page.getByRole('dialog', { name: '용어 설명' });
      await panel.waitFor();
      const details = panel.getByRole('link', { name: '자세히 보기 →' });
      const destination = await details.getAttribute('href');
      assert.ok(destination.startsWith('/glossary#'), destination);
      await details.click();
      await page.waitForURL('**/glossary#*');
      const targetId = decodeURIComponent(new URL(page.url()).hash.slice(1));
      assert.ok(await page.evaluate(id => !!document.getElementById(id), targetId), targetId);
      await page.getByRole('heading', { name: '용어사전', exact: true }).waitFor();
      const search = page.getByRole('searchbox');
      await search.fill('DFF');
      await page.waitForTimeout(150);
      assert.ok((await page.locator('main').innerText()).includes('연방기금'));
      await search.fill('콜금리');
      await page.waitForTimeout(150);
      assert.ok((await page.locator('main').innerText()).includes('콜금리'));
      await search.fill('존재하지않는용어987654');
      await page.getByText(/검색 결과가 없습니다|일치하는 용어가 없습니다|찾지 못했습니다/).waitFor();
      await page.getByRole('button', { name: '전체 용어 보기', exact: true }).click();
      assert.equal(await search.inputValue(), '');
      const categories = page.getByRole('group', { name: '용어 분야' });
      const category = categories.getByRole('button').nth(1);
      const categoryName = await category.innerText();
      await category.click();
      assert.equal(await category.getAttribute('aria-pressed'), 'true');
      const shownCategories = await page.locator('.dictionary-entry-title > span').allTextContents();
      assert.ok(shownCategories.length > 0 && shownCategories.every(value => value === categoryName));
      await page.getByRole('button', { name: '초기화', exact: true }).click();
      assert.equal(await categories.getByRole('button', { name: '전체', exact: true }).getAttribute('aria-pressed'), 'true');
      await search.fill('존재하지않는용어987654');
      await page.evaluate(() => { location.hash = ''; });
      await page.evaluate(id => { location.hash = id; }, targetId);
      await page.waitForFunction(id => document.activeElement?.id === id, targetId);
      assert.equal(await search.inputValue(), '');
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      if (process.env.ABC_SCREENSHOTS) {
        await search.scrollIntoViewIfNeeded();
        await page.screenshot({ path: process.env.ABC_SCREENSHOTS + '/abc-glossary-' + width + '.png' });
      }
      await page.goto(base + destination);
      assert.ok(await page.evaluate(id => !!document.getElementById(id), targetId));
      await page.close();
    }
  } finally {
    await browser.close();
  }
  console.log('Glossary passed desktop/mobile details navigation, direct entry links and search.');
})().catch(error => { console.error(error); process.exitCode = 1; });
