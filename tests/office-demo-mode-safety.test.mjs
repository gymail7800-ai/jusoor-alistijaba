import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const source = readFileSync(new URL('../office/index.html', import.meta.url), 'utf8');

test('office preview clearly identifies itself as local-only', () => {
  assert.match(source, /معاينة آمنة فقط/);
  assert.match(source, /لا يتم إرسال طلب حقيقي أو إنشاء رقم متابعة على الخادم/);
  assert.match(source, /تم إنشاء سجل تجريبي/);
  assert.match(source, /تجربة تتبع محلية/);
  assert.doesNotMatch(source, /modeBtn\.addEventListener\("click",\s*\(\)\s*=>\s*\{\s*liveMode\s*=\s*!liveMode/);
});
