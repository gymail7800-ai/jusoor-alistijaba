'use strict';
const { test, before, after } = require('node:test');
const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const { chromium } = require('playwright');

const BASE_URL = 'http://127.0.0.1:4173';
let server;
let browser;

before(async () => {
  server = spawn('python', ['-m', 'http.server', '4173', '--bind', '127.0.0.1'], { stdio: 'ignore' });
  server.unref();
  const start = Date.now();
  let ready = false;
  while (Date.now() - start < 10000) {
    try {
      const response = await fetch(BASE_URL, { signal: AbortSignal.timeout(500) });
      if (response.ok) { ready = true; break; }
    } catch {}
    await new Promise(resolve => setTimeout(resolve, 150));
  }
  if (!ready) throw new Error('registration preview server did not become ready');
  browser = await chromium.launch({ headless: true });
});

after(async () => {
  if (browser) await browser.close();
  if (server && server.exitCode === null && server.signalCode === null) server.kill('SIGTERM');
});

async function openPage() {
  const context = await browser.newContext();
  const externalRequests = [];
  await context.route('**/*', route => {
    const url = new URL(route.request().url());
    if (url.hostname === '127.0.0.1') return route.continue();
    externalRequests.push(url.href);
    return route.abort();
  });
  const page = await context.newPage();
  page.setDefaultTimeout(7000);
  await page.goto(BASE_URL, { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('#registrationForm');
  return { context, page, externalRequests };
}

async function completeSyntheticForm(page) {
  await page.locator('#fullName').fill('مستخدم اختبار اصطناعي');
  await page.locator('#phone').fill('770000000');
  await page.locator('#governorate').selectOption({ label: 'عدن' });
  await page.locator('#district').fill('منطقة اختبار غير حقيقية');
  await page.locator('#household').fill('4');
  await page.locator('input[name="needs"][value="water"]').check();
  await page.locator('#consent').check();
}

test('public entry is remote-registration-only and discloses disconnected prototype', async () => {
  const { context, page } = await openPage();
  try {
    assert.equal(await page.locator('html').getAttribute('lang'), 'ar');
    assert.equal(await page.locator('html').getAttribute('dir'), 'rtl');
    assert.match(await page.locator('h1').innerText(), /التسجيل عن بُعد/);
    assert.match(await page.locator('body').innerText(), /معاينة تطوير غير متصلة/);
    assert.equal(await page.locator('#registrationForm').count(), 1);
    assert.equal(await page.locator('[data-tab="donor"], [data-tab="field"], [data-tab="log"]').count(), 0);
    assert.match(await page.locator('body').innerText(), /لا تدخل بيانات حقيقية/);
  } finally {
    await context.close();
  }
});

test('required fields are validated locally without creating a submission', async () => {
  const { context, page, externalRequests } = await openPage();
  try {
    await page.locator('#registrationForm button[type="submit"]').click();
    assert.match(await page.locator('#result').innerText(), /يرجى استكمال الحقول المطلوبة/);
    assert.equal(await page.evaluate(() => localStorage.length), 0);
    assert.deepEqual(externalRequests, []);
  } finally {
    await context.close();
  }
});

test('valid synthetic input shows local-only validation and is never sent or stored', async () => {
  const { context, page, externalRequests } = await openPage();
  try {
    await completeSyntheticForm(page);
    await page.locator('#registrationForm button[type="submit"]').click();
    assert.match(await page.locator('#result').innerText(), /اكتمل التحقق المحلي/);
    assert.match(await page.locator('#result').innerText(), /لم تُرسل أي بيانات/);
    const state = await page.evaluate(async () => ({
      localStorage: localStorage.length,
      sessionStorage: sessionStorage.length,
      serviceWorkers: 'serviceWorker' in navigator ? (await navigator.serviceWorker.getRegistrations()).length : 0,
      indexedDb: 'databases' in indexedDB ? (await indexedDB.databases()).length : 0
    }));
    assert.deepEqual(state, { localStorage: 0, sessionStorage: 0, serviceWorkers: 0, indexedDb: 0 });
    assert.deepEqual(externalRequests, []);
  } finally {
    await context.close();
  }
});

test('form reset clears values and local validation notice', async () => {
  const { context, page } = await openPage();
  try {
    await completeSyntheticForm(page);
    await page.locator('#registrationForm button[type="submit"]').click();
    await page.locator('#registrationForm button[type="reset"]').click();
    assert.equal(await page.locator('#fullName').inputValue(), '');
    assert.equal(await page.locator('#result').isVisible(), false);
  } finally {
    await context.close();
  }
});

test('mobile widths have no horizontal overflow and controls meet 44px target', async () => {
  const { context, page } = await openPage();
  try {
    for (const width of [320, 360, 390, 412]) {
      await page.setViewportSize({ width, height: 820 });
      const metrics = await page.evaluate(() => {
        const controls = [...document.querySelectorAll('button, input:not([type="checkbox"]), select, textarea, label.choice, label.consent')]
          .filter(el => {
            const r = el.getBoundingClientRect();
            return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== 'hidden';
          })
          .map(el => ({ tag: el.tagName, height: el.getBoundingClientRect().height }));
        const overflowing = [...document.querySelectorAll('body *')]
          .map(el => ({ tag: el.tagName, id: el.id, left: el.getBoundingClientRect().left, right: el.getBoundingClientRect().right }))
          .filter(el => el.right > innerWidth + 1 || el.left < -1).slice(0, 8);
        return { document: document.documentElement.scrollWidth, body: document.body.scrollWidth, controls, overflowing };
      });
      assert.ok(metrics.document <= width + 1, 'document horizontal overflow at ' + width + ': ' + JSON.stringify(metrics));
      assert.ok(metrics.body <= width + 1, 'body horizontal overflow at ' + width + ': ' + JSON.stringify(metrics));
      assert.equal(metrics.overflowing.length, 0, 'element outside viewport at ' + width + ': ' + JSON.stringify(metrics.overflowing));
      assert.ok(metrics.controls.every(item => item.height >= 44), 'touch target below 44px at ' + width + ': ' + JSON.stringify(metrics.controls));
    }
  } finally {
    await context.close();
  }
});

test('hostile text is not interpreted as HTML', async () => {
  const { context, page } = await openPage();
  try {
    await page.locator('#fullName').fill('<img src=x onerror=alert(1)>');
    assert.equal(await page.locator('#registrationForm img').count(), 0);
    assert.equal(await page.evaluate(() => window.__xssExecuted === true), false);
  } finally {
    await context.close();
  }
});
