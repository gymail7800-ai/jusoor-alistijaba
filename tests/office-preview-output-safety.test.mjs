import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const office = readFileSync(path.join(root, 'office/index.html'), 'utf8');

test('office preview escapes user-controlled and RPC output before HTML rendering', () => {
  assert.match(office, /function escapeHTML\(value\)/);
  assert.match(office, /String\(value\)\.replace\(\/\[&<>"'\]\/g/);
  for (const expression of [
    'escapeHTML(area)', 'escapeHTML(need)', 'escapeHTML(JSON.stringify(res))',
    'escapeHTML(def)', 'escapeHTML(ref)', 'escapeHTML(item.status)',
    'escapeHTML(item.need)', 'escapeHTML(item.area)'
  ]) assert.ok(office.includes(expression), 'missing escaped output: ' + expression);
});

test('office output keeps dynamic values escaped in both preview and tracking panels', () => {
  assert.match(office, /تم إنشاء سجل تجريبي — \$\{escapeHTML\(code\)\}/);
  assert.match(office, /لا يوجد سجل بهذا الرقم داخل جلسة المعاينة الحالية: \$\{escapeHTML\(ref\)\}/);
});
