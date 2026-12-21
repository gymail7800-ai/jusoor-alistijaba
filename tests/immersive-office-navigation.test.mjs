import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const office = readFileSync(path.join(root, 'office/index.html'), 'utf8');
const navigation = readFileSync(path.join(root, 'assets/js/navigation.js'), 'utf8');
const app = readFileSync(path.join(root, 'index.html'), 'utf8');
const sw = readFileSync(path.join(root, 'sw.js'), 'utf8');

test('embedded office exposes the three real service destinations', () => {
  for (const tab of ['register', 'registry', 'admin']) {
    assert.match(office, new RegExp('data-jusoor-tab="' + tab + '"'));
  }
  assert.match(office, /embed-portal-nav/);
  assert.match(office, /JUSOOR_NAVIGATE/);
});

test('office service actions are allow-listed and use same-origin messaging', () => {
  assert.match(office, /\["register",\s*"registry",\s*"admin"\]\.includes\(tab\)/);
  assert.match(office, /window\.parent\.postMessage\(\{ type: "JUSOOR_NAVIGATE", tab \}, window\.location\.origin\)/);
});

test('main application receives office navigation and opens existing service views', () => {
  assert.match(navigation, /event\.origin !== window\.location\.origin/);
  assert.match(navigation, /event\.source !== officeFrame\?\.contentWindow/);
  assert.match(navigation, /switchTab\(message\.tab\)/);
  for (const id of ['view-register', 'view-registry', 'view-admin']) assert.ok(app.includes('id="' + id + '"'));
});

test('registration remains the existing application form, not a visual simulation', () => {
  assert.match(app, /id="displacedRegForm"/);
  assert.match(app, /onsubmit="submitBeneficiary\(event\)"/);
  assert.match(app, /id="regSubmitBtn"/);
});

test('PWA cache version advances for the office navigation release', () => {
  assert.match(sw, /jusoor-pwa-v14/);
});
