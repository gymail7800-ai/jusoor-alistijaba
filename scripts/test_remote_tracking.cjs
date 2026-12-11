const { test } = require('node:test');
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const path = require('node:path');
const { pathToFileURL } = require('node:url');

test('tracking preview exposes only fixed synthetic references and no persistence/network', async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const context = await browser.newContext({ viewport: { width: 360, height: 800 } });
    const page = await context.newPage();
    const external = [];
    page.on('request', request => { if (!request.url().startsWith('file://')) external.push(request.url()); });
    await page.goto(pathToFileURL(path.join(__dirname, '..', 'remote-registration-tracking-preview.html')).href);
    await page.locator('#reference').fill('DEMO-REG-0001');
    await page.getByRole('button', { name: 'عرض الحالة التجريبية' }).click();
    assert.equal(await page.locator('#status').textContent(), 'استلام تجريبي');
    assert.equal(await page.locator('#steps .step').count(), 5);
    await page.locator('#reference').fill('REAL-REQUEST-123');
    await page.getByRole('button', { name: 'عرض الحالة التجريبية' }).click();
    assert.equal(await page.locator('#error').isVisible(), true);
    assert.equal(await page.locator('#result').isVisible(), false);
    assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length), 0);
    assert.deepEqual(external, []);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
    await page.reload();
    assert.equal(await page.locator('#result').isVisible(), false);
  } finally { await browser.close(); }
});
