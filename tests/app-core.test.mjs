import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import vm from 'node:vm';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const source = readFileSync(path.join(root, 'assets/js/core.js'), 'utf8');

function helpers() {
  const context = {};
  vm.runInNewContext(source + '\nglobalThis.api = { esc, normalizeWa, buildWaUrl };', context, { timeout: 1000 });
  return context.api;
}

test('esc safely encodes HTML-sensitive characters', () => {
  const { esc } = helpers();
  assert.equal(esc('<tag attr="x">\'&'), '&lt;tag attr=&quot;x&quot;&gt;&#39;&amp;');
  assert.equal(esc(null), '');
});

test('normalizeWa removes Yemen country prefix and leading zero', () => {
  const { normalizeWa } = helpers();
  assert.equal(normalizeWa('+967 777 123 456'), '777123456');
  assert.equal(normalizeWa('00967 777 123 456'), '777123456');
  assert.equal(normalizeWa('0777123456'), '777123456');
});

test('buildWaUrl encodes message text and rejects empty numbers', () => {
  const { buildWaUrl } = helpers();
  assert.equal(buildWaUrl('', 'hello'), '#');
  assert.equal(buildWaUrl('0777123456', 'مرحبا بالعالم'), 'https://wa.me/967777123456?text=%D9%85%D8%B1%D8%AD%D8%A8%D8%A7%20%D8%A8%D8%A7%D9%84%D8%B9%D8%A7%D9%84%D9%85');
});
