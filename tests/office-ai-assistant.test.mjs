import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const read = (file) => readFileSync(path.join(root, file), 'utf8');
const office = read('office/index.html');
const app = read('index.html');
const assistant = read('assets/js/office-assistant.js');
const css = read('assets/jusoor-office-assistant.css');
const functionSource = read('supabase/functions/jusoor-ai-chat/index.ts');
const config = read('supabase/config.toml');
const sw = read('sw.js');

test('every office avatar can open its department-specific assistant', () => {
  assert.match(office, /id="dAssistant"/);
  assert.match(office, /JUSOOR_OPEN_ASSISTANT/);
  assert.match(assistant, /event\.origin !== window\.location\.origin/);
  assert.match(assistant, /event\.source !== officeFrame\?\.contentWindow/);
  for (const id of ['GATE', 'OPS-01', 'UX-02', 'DATA-03', 'REV-04', 'FIELD-05', 'QA-06']) {
    assert.ok(assistant.includes("'" + id + "'") || assistant.includes('"' + id + '"'));
    assert.ok(functionSource.includes('"' + id + '"') || functionSource.includes("'" + id + "'"));
  }
});

test('assistant is connected to the existing Supabase client and Edge Function', () => {
  assert.match(app, /jusoor-office-assistant\.css/);
  assert.match(app, /jusoor-ai-assistant/);
  assert.match(app, /assets\/js\/office-assistant\.js/);
  assert.match(assistant, /window\.jusoorSupabase/);
  assert.match(assistant, /signInAnonymously/);
  assert.match(assistant, /functions\.invoke\('jusoor-ai-chat'/);
});

test('assistant protects visitor privacy and routes sensitive tasks to secure forms', () => {
  assert.match(app, /لا ترسل/);
  assert.match(app, /بيانات شخصية/);
  assert.match(assistant, /data-ai-register/);
  assert.match(assistant, /data-ai-track/);
  assert.match(functionSource, /containsContactData/);
  assert.match(functionSource, /PERSONAL_CONTACT_DATA_NOT_ALLOWED/);
  assert.match(functionSource, /لا تطلب الاسم أو الهاتف أو الهوية/);
  assert.match(functionSource, /لا تملك اتصالاً بقاعدة بيانات الطلبات/);
  assert.doesNotMatch(functionSource, /SUPABASE_SERVICE_ROLE_KEY|service_role|\.from\(/);
});

test('AI function requires a valid Supabase user JWT and limits usage', () => {
  assert.match(config, /verify_jwt\s*=\s*true/);
  assert.match(functionSource, /authorization\.startsWith\("Bearer "\)/);
  assert.match(functionSource, /MAX_REQUESTS_PER_WINDOW\s*=\s*8/);
  assert.match(functionSource, /message\.length\s*>\s*900/);
  assert.match(functionSource, /Access-Control-Allow-Origin/);
  assert.doesNotMatch(functionSource, /Access-Control-Allow-Origin["']\s*:\s*["']\*/);
});

test('assistant chat is not cached or persisted and PWA shell includes new assets', () => {
  assert.match(css, /jusoor-ai-assistant/);
  assert.match(assistant, /messages\.replaceChildren\(\)/);
  assert.doesNotMatch(assistant, /localStorage|sessionStorage|indexedDB/);
  assert.match(sw, /jusoor-pwa-v14/);
  assert.match(sw, /office-assistant\.js/);
  assert.match(sw, /jusoor-office-assistant\.css/);
});
