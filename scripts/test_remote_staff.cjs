const { test } = require('node:test');
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const path = require('node:path');
const { pathToFileURL } = require('node:url');

test('staff preview demonstrates least-privilege roles without real authorization', async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const context = await browser.newContext({ viewport: { width: 360, height: 800 } });
    const page = await context.newPage();
    const external = [];
    page.on('request', request => { if (!request.url().startsWith('file://')) external.push(request.url()); });
    await page.goto(pathToFileURL(path.join(__dirname, '..', 'remote-registration-staff-preview.html')).href);
    assert.equal(await page.locator('#queue .item').count(), 2);
    const review = page.locator('#review'), needInfo = page.locator('#needInfo');
    await page.locator('#roleSelect').selectOption('intake_worker');
    assert.equal(await review.isDisabled(), true);
    assert.equal(await needInfo.isDisabled(), false);
    await needInfo.click();
    assert.match(await page.locator('#caseStatus').textContent(), /معلومات إضافية مطلوبة/);
    await page.locator('#roleSelect').selectOption('auditor');
    assert.equal(await review.isDisabled(), true);
    assert.equal(await needInfo.isDisabled(), true);
    await page.locator('#roleSelect').selectOption('reviewer');
    assert.equal(await review.isDisabled(), false);
    await review.click();
    assert.match(await page.locator('#caseStatus').textContent(), /اكتملت مراجعة شكلية/);
    assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length), 0);
    assert.deepEqual(external, []);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
    await page.reload();
    assert.match(await page.locator('#caseStatus').textContent(), /بانتظار المراجعة/);
    assert.equal(await page.locator('#roleSelect').inputValue(), 'reviewer');
  } finally { await browser.close(); }
});
