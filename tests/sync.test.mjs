import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import vm from 'node:vm';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const source = readFileSync(path.join(root, 'assets/js/sync.js'), 'utf8');

function createSyncEnvironment(items = []) {
  const queueItems = [...items];
  const deleted = [];
  const added = [];
  const calls = [];
  const feedback = [];
  const context = {
    navigator: { onLine: true },
    offlineDB: { queue: {
      async add(item) { added.push(item); },
      async toArray() { return [...queueItems]; },
      async delete(id) { deleted.push(id); }
    } },
    sb: { from(table) { return { async insert(payload) {
      calls.push({ table, payload });
      return table === 'beneficiary_pii' ? { error: new Error('synthetic failure') } : { error: null };
    } }; } },
    benState: { list: [], piiMap: {} },
    renderDisplacedTicker() { calls.push('renderDisplacedTicker'); },
    updateStats() { calls.push('updateStats'); },
    renderRegistryView() { calls.push('renderRegistryView'); },
    renderAdminViews() { calls.push('renderAdminViews'); },
    showRegFeedback(...args) { feedback.push(args); }
  };
  vm.runInNewContext(source, context, { timeout: 1000 });
  const originalLoadBenCloud = context.loadBenCloud;
  context.updateNetAndQueueUI = async () => { calls.push('updateNetAndQueueUI'); };
  context.loadBenCloud = async () => { calls.push('loadBenCloud'); };
  return { context, queueItems, deleted, added, calls, feedback, originalLoadBenCloud };
}

test('enqueueOffline adds a timestamped item and refreshes queue status', async () => {
  const env = createSyncEnvironment();
  const payload = [{ beneficiary_ref: 'SYNTHETIC-1' }];
  const result = await env.context.enqueueOffline('insert', 'beneficiaries', payload);
  assert.equal(result, true);
  assert.equal(env.added.length, 1);
  assert.equal(env.added[0].kind, 'insert');
  assert.equal(env.added[0].table, 'beneficiaries');
  assert.equal(env.added[0].payload, payload);
  assert.ok(Number.isFinite(Date.parse(env.added[0].created_at)));
  assert.equal(env.calls.includes('updateNetAndQueueUI'), true);
});

test('flushOfflineQueue deletes successful writes but retains failed writes', async () => {
  const items = [
    { id: 1, kind: 'insert', table: 'beneficiaries', payload: [{ beneficiary_ref: 'SYNTHETIC-1' }] },
    { id: 2, kind: 'insert', table: 'beneficiary_pii', payload: [{ beneficiary_ref: 'SYNTHETIC-1' }] }
  ];
  const env = createSyncEnvironment(items);
  await env.context.flushOfflineQueue(true);
  assert.deepEqual(env.deleted, [1]);
  assert.equal(env.calls.some(x => x === 'loadBenCloud'), true);
  assert.equal(env.calls.some(x => x === 'updateNetAndQueueUI'), true);
  assert.equal(env.feedback.length, 1);
  assert.equal(env.feedback[0][1], true);
});

test('loadBenCloud keeps local rendering available while offline', async () => {
  const env = createSyncEnvironment();
  env.context.navigator.onLine = false;
  env.context.sb = null;
  await env.originalLoadBenCloud();
  assert.deepEqual(env.calls, ['renderDisplacedTicker', 'updateStats']);
});
