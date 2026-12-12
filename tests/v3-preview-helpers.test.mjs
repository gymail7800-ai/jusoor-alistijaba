import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import vm from 'node:vm';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const html = readFileSync(path.join(root, 'previews/v3-preview.html'), 'utf8');

function extractFunction(name, nextName) {
  const start = html.indexOf(`function ${name}(`);
  const end = html.indexOf(`function ${nextName}(`, start);
  assert.notEqual(start, -1, `missing function: ${name}`);
  assert.notEqual(end, -1, `missing function boundary: ${nextName}`);
  return html.slice(start, end).trim();
}

const source = [
  extractFunction('round2', 'fmtDate'),
  extractFunction('norm', 'uid'),
  extractFunction('durText', 'durHours'),
  extractFunction('feeOf', 'haversine'),
  extractFunction('haversine', 'hashCode'),
  extractFunction('checkDuplicate', 'createGap'),
  'globalThis.helpers = { round2, norm, durText, feeOf, haversine, checkDuplicate };'
].join('\n\n');

function createHelpers(gaps = []) {
  const sandbox = {
    FEE_RATE: 0.07,
    DUP_RADIUS_M: 300,
    state: { gaps }
  };
  vm.runInNewContext(source, sandbox, { timeout: 1000 });
  return sandbox.helpers;
}

test('round2 rounds monetary values to two decimal places', () => {
  const { round2 } = createHelpers();
  assert.equal(round2(1.239), 1.24);
  assert.equal(round2('12.5'), 12.5);
});

test('durText formats hours and days in Arabic', () => {
  const { durText } = createHelpers();
  assert.equal(durText(4, 'h'), '4 ساعات');
  assert.equal(durText(1, 'h'), '1 ساعة');
  assert.equal(durText(5, 'd'), '5 أيام');
});

test('feeOf calculates the configured 7 percent fee', () => {
  const { feeOf } = createHelpers();
  assert.equal(feeOf(100), 7);
  assert.equal(feeOf(123.456), 8.64);
});

test('checkDuplicate detects matching need and normalized location', () => {
  const existing = {
    status: 'verified',
    need: 'water',
    governorate: 'عدن',
    district: 'خور مكسر',
    site: 'مخيم النور'
  };
  const { checkDuplicate } = createHelpers([existing]);
  const found = checkDuplicate({
    need: 'water',
    governorate: 'عدن',
    district: 'خور مكسر',
    site: 'مخيم النور'
  });
  assert.equal(found.g, existing);
  assert.match(found.reason, /نفس المحافظة/);
});

test('checkDuplicate detects same-need GPS proximity within 300 meters', () => {
  const existing = {
    status: 'verified',
    need: 'water',
    governorate: 'عدن',
    district: 'خور مكسر',
    site: 'موقع أ',
    gps: { lat: 12.8, lng: 45.0 }
  };
  const { checkDuplicate } = createHelpers([existing]);
  const found = checkDuplicate({
    need: 'water',
    governorate: 'عدن',
    district: 'منطقة أخرى',
    site: 'موقع ب',
    gps: { lat: 12.8005, lng: 45.0 }
  });
  assert.equal(found.g, existing);
  assert.match(found.reason, /على بعد/);
});

test('checkDuplicate ignores delivered gaps and different needs', () => {
  const delivered = {
    status: 'delivered',
    need: 'water',
    governorate: 'عدن',
    district: 'خور مكسر',
    site: 'مخيم النور'
  };
  const { checkDuplicate } = createHelpers([delivered]);
  assert.equal(checkDuplicate({
    need: 'water',
    governorate: 'عدن',
    district: 'خور مكسر',
    site: 'مخيم النور'
  }), null);
  assert.equal(checkDuplicate({
    need: 'food',
    governorate: 'عدن',
    district: 'خور مكسر',
    site: 'مخيم النور'
  }), null);
});
