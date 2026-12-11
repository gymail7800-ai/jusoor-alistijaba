const { test } = require('node:test');
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const path = require('node:path');
const { pathToFileURL } = require('node:url');

test('remote registration preview is mobile-friendly, fictional-only and non-persistent', async () => {
  const browser = await chromium.launch({ headless: true });
  try {
    const context = await browser.newContext({ viewport: { width: 360, height: 800 } });
    const page = await context.newPage();
    const externalRequests = [];
    page.on('request', request => {
      if (!request.url().startsWith('file://')) externalRequests.push(request.url());
    });
    await page.goto(pathToFileURL(path.join(__dirname, '..', 'remote-registration-preview.html')).href);
    await page.getByLabel('اسم تجريبي أو رمز مستعار').fill('أسرة اختبار 01');
    await page.getByLabel('وسيلة تواصل وهمية').fill('700000000');
    await page.getByLabel('المحافظة العامة').selectOption({ label: 'عدن' });
    await page.getByLabel('عدد أفراد الأسرة').selectOption('4');
    await page.getByLabel('الغذاء').check();
    await page.locator('#demoConsent').check();
    await page.getByRole('button', { name: 'تجربة التسجيل الوهمي' }).click();
    await page.getByText('تم إنشاء مرجع تجريبي داخل الصفحة فقط.').waitFor();
    assert.match(await page.locator('#reference').textContent(), /^DEMO-REG-\d{4}$/);
    assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length), 0);
    assert.deepEqual(externalRequests, []);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    assert.equal(overflow, false, 'registration page overflows the 360px mobile viewport');
    await page.reload();
    assert.equal(await page.locator('#result').isVisible(), false, 'demo result unexpectedly persisted after refresh');
    await context.close();
  } finally {
    await browser.close();
  }
});
