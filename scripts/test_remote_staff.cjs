const { test } = require('node:test');
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const path = require('node:path');
const { pathToFileURL } = require('node:url');

test('staff review preview is synthetic, human-operated and ephemeral', async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const context = await browser.newContext({ viewport: { width: 360, height: 800 } });
    const page = await context.newPage();
    const external = [];
    page.on('request', request => { if (!request.url().startsWith('file://')) external.push(request.url()); });
    await page.goto(pathToFileURL(path.join(__dirname, '..', 'remote-registration-staff-preview.html')).href);
    assert.equal(await page.locator('#queue .item').count(), 2);
    await page.getByRole('button', { name: 'تسجيل اكتمال المراجعة الوهمية' }).click();
    assert.match(await page.locator('#caseStatus').textContent(), /اكتملت مراجعة شكلية/);
    await page.getByRole('button', { name: 'تحديد: معلومات إضافية مطلوبة' }).click();
    assert.match(await page.locator('#caseStatus').textContent(), /معلومات إضافية مطلوبة/);
    assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length), 0);
    assert.deepEqual(external, []);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
    await page.reload();
    assert.match(await page.locator('#caseStatus').textContent(), /بانتظار المراجعة/);
  } finally { await browser.close(); }
});
