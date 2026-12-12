import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import vm from 'node:vm';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const source = readFileSync(path.join(root, 'assets/js/theme.js'), 'utf8');

function createThemeEnvironment(saved = '', systemDark = false) {
  const classes = new Set();
  const elements = {};
  elements.themeToggleBtn = { textContent: '' };
  elements.themeColorMeta = { attributes: {}, setAttribute(name, value) { this.attributes[name] = value; } };
  elements.registrySearchInput = { classes: new Set(), classList: { add(value) { elements.registrySearchInput.classes.add(value); } } };
  const store = new Map(saved ? [['jusoor_theme', saved]] : []);
  const context = {
    document: {
      documentElement: { classList: {
        toggle(name, enabled) { if (enabled) classes.add(name); else classes.delete(name); },
        contains(name) { return classes.has(name); }
      } },
      getElementById(id) { return elements[id] || null; }
    },
    localStorage: {
      getItem(key) { return store.get(key) ?? null; },
      setItem(key, value) { store.set(key, value); }
    },
    window: { matchMedia() { return { matches: systemDark }; } }
  };
  vm.runInNewContext(source + '\nglobalThis.themeApi = { applyTheme, toggleTheme, initTheme };', context, { timeout: 1000 });
  return { classes, elements, store, api: context.themeApi };
}

test('saved dark preference is applied to the page controls', () => {
  const env = createThemeEnvironment('dark', false);
  assert.equal(env.classes.has('dark'), true);
  assert.equal(env.elements.themeToggleBtn.textContent, '☀️ الوضع الفاتح');
  assert.equal(env.elements.themeColorMeta.attributes.content, '#0f172a');
  assert.equal(env.elements.registrySearchInput.classes.has('directory-search-input'), true);
});

test('system dark preference is used when no saved preference exists', () => {
  const env = createThemeEnvironment('', true);
  assert.equal(env.classes.has('dark'), true);
  assert.equal(env.store.get('jusoor_theme'), 'dark');
});

test('toggleTheme switches theme and persists the new preference', () => {
  const env = createThemeEnvironment('dark', false);
  env.api.toggleTheme();
  assert.equal(env.classes.has('dark'), false);
  assert.equal(env.store.get('jusoor_theme'), 'light');
  assert.equal(env.elements.themeToggleBtn.textContent, '🌙 الوضع الداكن');
});
