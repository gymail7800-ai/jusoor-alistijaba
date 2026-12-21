import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const html = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
const css = readFileSync(new URL('../assets/jusoor-motion-experience.css', import.meta.url), 'utf8');
const sw = readFileSync(new URL('../sw.js', import.meta.url), 'utf8');

test('main application loads the motion-office design layer', () => {
  assert.match(html, /assets\/jusoor-motion-experience\.css\?v=3/);
  assert.match(css, /#mainContent>\.marib-hero/);
  assert.match(css, /#view-registry #displacedMap/);
  assert.match(css, /#view-admin #saasAdminShell/);
});

test('motion-office design remains available through the PWA cache', () => {
  assert.match(sw, /jusoor-pwa-v14/);
  assert.match(sw, /\.\/assets\/jusoor-motion-experience\.css/);
});

test('visual layer keeps accessible reduced-motion and mobile rules', () => {
  assert.match(css, /prefers-reduced-motion/);
  assert.match(css, /max-width:720px/);
  assert.match(css, /focus-visible/);
});


test('3D office hotspots navigate to real app tabs through a same-origin bridge', () => {
  const office = readFileSync(new URL('../office/index.html', import.meta.url), 'utf8');
  const navigation = readFileSync(new URL('../assets/js/navigation.js', import.meta.url), 'utf8');
  assert.match(office, /JUSOOR_NAVIGATE/);
  assert.match(office, /window\.location\.origin/);
  assert.match(navigation, /event\.origin !== window\.location\.origin/);
  assert.match(navigation, /event\.source !== officeFrame\?\.contentWindow/);
  assert.match(navigation, /switchTab\(message\.tab\)/);
});

test('the office is interactive and page scrolling is replaced by a bounded content panel', () => {
  assert.match(css, /#jusoor-3d-stage iframe \{[\s\S]*pointer-events:auto/);
  assert.match(css, /height:100dvh; min-height:100dvh; overflow:hidden/);
  assert.match(css, /max-height:55dvh/);
  assert.match(css, /jusoor-no-3d/);
});


test('3D office is the primary navigation and floating shortcut bar is fallback-only', () => {
  assert.match(css, /not\(\.jusoor-no-3d\):not\(\.jusoor-lite-mode\) #jusoorOpsHud\s*\{\s*display:none!important/);
  assert.match(css, /اختر محطة مضيئة داخل المكتب لفتح القسم/);
  assert.match(css, /jusoor-no-3d/);
  assert.match(css, /jusoor-lite-mode/);
});
