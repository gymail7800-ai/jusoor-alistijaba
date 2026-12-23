import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const office = readFileSync(path.join(root, 'office/index.html'), 'utf8');

test('mobile office layout respects safe areas and keeps navigation usable', () => {
  assert.match(office, /viewport-fit=cover/);
  assert.match(office, /@media \(max-width: 600px\)/);
  assert.match(office, /env\(safe-area-inset-top\)/);
  assert.match(office, /env\(safe-area-inset-bottom\)/);
  assert.match(office, /\.top-actions[\s\S]*?overflow-x: auto/);
  assert.match(office, /\.dock[\s\S]*?justify-content: flex-start/);
});

test('compact devices use a lower-cost WebGL configuration', () => {
  assert.match(office, /const compactDevice = window\.matchMedia/);
  assert.match(office, /antialias: !compactDevice/);
  assert.match(office, /powerPreference: compactDevice \? "low-power"/);
  assert.match(office, /compactDevice \? 1\.35 : 2/);
  assert.match(office, /renderer\.shadowMap\.enabled = !compactDevice/);
});
