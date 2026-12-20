import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const html = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
const css = readFileSync(new URL('../assets/jusoor-motion-experience.css', import.meta.url), 'utf8');
const sw = readFileSync(new URL('../sw.js', import.meta.url), 'utf8');

test('main application loads the motion-office design layer', () => {
  assert.match(html, /assets\/jusoor-motion-experience\.css\?v=1/);
  assert.match(css, /#mainContent>\.marib-hero/);
  assert.match(css, /#view-registry #displacedMap/);
  assert.match(css, /#view-admin #saasAdminShell/);
});

test('motion-office design remains available through the PWA cache', () => {
  assert.match(sw, /jusoor-pwa-v10/);
  assert.match(sw, /\.\/assets\/jusoor-motion-experience\.css/);
});

test('visual layer keeps accessible reduced-motion and mobile rules', () => {
  assert.match(css, /prefers-reduced-motion/);
  assert.match(css, /max-width:720px/);
  assert.match(css, /focus-visible/);
});
