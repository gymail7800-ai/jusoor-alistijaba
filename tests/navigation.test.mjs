import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import vm from 'node:vm';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const source = readFileSync(path.join(root, 'assets/js/navigation.js'), 'utf8');

function createNavigationEnvironment() {
  const view = { classList: { added: [], removed: [], add(x) { this.added.push(x); }, remove(x) { this.removed.push(x); } } };
  const tabButtons = [
    { dataset: { tab: 'donor' }, className: '' },
    { dataset: { tab: 'registry' }, className: '' }
  ];
  const calls = [];
  let scheduled = null;
  const context = {
    document: {
      querySelectorAll(selector) {
        if (selector === '.view') return [view];
        if (selector === '.tab-btn') return tabButtons;
        return [];
      },
      getElementById(id) { return id === 'view-registry' ? view : null; }
    },
    setTimeout(fn, delay) { scheduled = { fn, delay }; },
    benState: { map: { invalidateSize() { calls.push('invalidateSize'); } } },
    initMap() { calls.push('initMap'); },
    renderRegistryView() { calls.push('renderRegistryView'); },
    renderAdminViews() { calls.push('renderAdminViews'); },
    window: {}
  };
  vm.runInNewContext(source + '\nwindow.switchTab = switchTab;', context, { timeout: 1000 });
  return { context, view, tabButtons, calls, get scheduled() { return scheduled; } };
}

test('switchTab hides existing views and marks the selected tab', () => {
  const env = createNavigationEnvironment();
  env.context.window.switchTab('donor');
  assert.deepEqual(env.view.classList.added, ['hidden']);
  assert.equal(env.tabButtons[0].className.includes('bg-emerald-600'), true);
  assert.equal(env.tabButtons[1].className.includes('bg-slate-100'), true);
});

test('registry navigation initializes map and registry rendering', () => {
  const env = createNavigationEnvironment();
  env.context.window.switchTab('registry');
  assert.deepEqual(env.calls, ['initMap', 'renderRegistryView']);
  assert.equal(env.scheduled.delay, 120);
  env.scheduled.fn();
  assert.equal(env.calls.includes('invalidateSize'), true);
});

test('admin navigation renders the administration views', () => {
  const env = createNavigationEnvironment();
  env.context.window.switchTab('admin');
  assert.deepEqual(env.calls, ['renderAdminViews']);
});
