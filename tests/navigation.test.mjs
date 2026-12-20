import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import vm from 'node:vm';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const source = readFileSync(path.join(root, 'assets/js/navigation.js'), 'utf8');

function makeClassList() {
  const values = new Set();
  return {
    add(value) { values.add(value); },
    remove(value) { values.delete(value); },
    contains(value) { return values.has(value); }
  };
}

function createNavigationEnvironment() {
  const views = ['register', 'registry', 'admin'].map(tab => ({
    id: 'view-' + tab,
    classList: makeClassList(),
    attributes: {},
    setAttribute(name, value) { this.attributes[name] = value; }
  }));
  const tabButtons = ['register', 'registry', 'admin'].map(tab => ({
    dataset: { tab },
    className: '',
    attributes: {},
    setAttribute(name, value) { this.attributes[name] = value; },
    focus() { this.focused = true; },
    closest(selector) { return selector === '.tab-btn' ? this : null; }
  }));
  const stage = { dataset: {} };
  const body = { dataset: {}, classList: makeClassList() };
  const calls = [];
  let scheduled = null;
  let readyHandler = null;
  let keydownHandler = null;
  const context = {
    document: {
      body,
      documentElement: { dir: 'rtl' },
      addEventListener(name, handler) { if (name === 'DOMContentLoaded') readyHandler = handler; if (name === 'keydown') keydownHandler = handler; },
      querySelectorAll(selector) {
        if (selector === '.view') return views;
        if (selector === '.tab-btn') return tabButtons;
        return [];
      },
      getElementById(id) {
        if (id === 'jusoor-3d-stage') return stage;
        return views.find(view => view.id === id) || null;
      }
    },
    setTimeout(fn, delay) { scheduled = { fn, delay }; },
    benState: { map: { invalidateSize() { calls.push('invalidateSize'); } } },
    initMap() { calls.push('initMap'); },
    renderRegistryView() { calls.push('renderRegistryView'); },
    renderAdminViews() { calls.push('renderAdminViews'); },
    window: {}
  };
  vm.runInNewContext(source + '\nwindow.switchTab = switchTab;', context, { timeout: 1000 });
  return { context, views, tabButtons, stage, body, calls, keydownHandler, get scheduled() { return scheduled; }, get readyHandler() { return readyHandler; } };
}

test('switchTab displays the selected screen and updates accessible navigation state', () => {
  const env = createNavigationEnvironment();
  env.context.window.switchTab('registry');
  assert.equal(env.views.find(v => v.id === 'view-registry').attributes['aria-hidden'], 'false');
  assert.equal(env.views.find(v => v.id === 'view-register').attributes['aria-hidden'], 'true');
  assert.equal(env.tabButtons.find(b => b.dataset.tab === 'registry').attributes['aria-pressed'], 'true');
  assert.equal(env.tabButtons.find(b => b.dataset.tab === 'register').attributes['aria-pressed'], 'false');
  assert.equal(env.body.dataset.activeSection, 'registry');
  assert.equal(env.stage.dataset.activeSection, 'registry');
});

test('registry navigation initializes and resizes the map after rendering', () => {
  const env = createNavigationEnvironment();
  env.context.window.switchTab('registry');
  assert.deepEqual(env.calls, ['initMap', 'renderRegistryView']);
  assert.equal(env.scheduled.delay, 120);
  env.scheduled.fn();
  assert.equal(env.calls.includes('invalidateSize'), true);
});

test('admin navigation renders administration views', () => {
  const env = createNavigationEnvironment();
  env.context.window.switchTab('admin');
  assert.deepEqual(env.calls, ['renderAdminViews']);
});

test('unknown navigation targets are ignored without changing the active screen', () => {
  const env = createNavigationEnvironment();
  env.context.window.switchTab('donor');
  assert.equal(env.body.dataset.activeSection, undefined);
  assert.equal(env.tabButtons.every(button => button.attributes['aria-pressed'] === undefined), true);
});


test('tab navigation exposes selected state and roving keyboard focus', () => {
  const env = createNavigationEnvironment();
  env.context.window.switchTab('registry');
  const registry = env.tabButtons.find(button => button.dataset.tab === 'registry');
  const register = env.tabButtons.find(button => button.dataset.tab === 'register');
  assert.equal(registry.attributes['aria-selected'], 'true');
  assert.equal(registry.attributes.tabindex, '0');
  assert.equal(register.attributes['aria-selected'], 'false');
  assert.equal(register.attributes.tabindex, '-1');
  let prevented = false;
  env.keydownHandler({ target: registry, key: 'ArrowLeft', preventDefault() { prevented = true; } });
  assert.equal(prevented, true);
  assert.equal(env.body.dataset.activeSection, 'admin');
  assert.equal(env.tabButtons.find(button => button.dataset.tab === 'admin').focused, true);
});

test('Home and End keys move to the first and last sections', () => {
  const env = createNavigationEnvironment();
  const registry = env.tabButtons.find(button => button.dataset.tab === 'registry');
  env.keydownHandler({ target: registry, key: 'Home', preventDefault() {} });
  assert.equal(env.body.dataset.activeSection, 'register');
  const register = env.tabButtons.find(button => button.dataset.tab === 'register');
  env.keydownHandler({ target: register, key: 'End', preventDefault() {} });
  assert.equal(env.body.dataset.activeSection, 'admin');
});
