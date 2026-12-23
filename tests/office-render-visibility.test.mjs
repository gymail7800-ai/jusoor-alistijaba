import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const office = readFileSync(path.join(root, 'office/index.html'), 'utf8');

test('3D office rendering pauses while the document is hidden and resumes when visible', () => {
  assert.match(office, /let animationFrameId = 0/);
  assert.match(office, /if \(document\.hidden\) return/);
  assert.match(office, /document\.addEventListener\("visibilitychange"/);
  assert.match(office, /cancelAnimationFrame\(animationFrameId\)/);
  assert.match(office, /if \(!document\.hidden && !animationFrameId\)/);
  assert.match(office, /clock\.getDelta\(\);\s*startAnimation\(\)/);
});
