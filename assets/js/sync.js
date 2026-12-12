async function updateNetAndQueueUI() {
      const online = navigator.onLine;
      const netBadge = document.getElementById('netStatusBadge');
      netBadge.textContent = online ? 'متصل بالشبكة' : 'وضع عدم الاتصال';
      netBadge.className = 'px-2.5 py-1 rounded-full font-bold ' + (online ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800');
      let qCount = 0;
      if (offlineDB) { try { qCount = await offlineDB.queue.count(); } catch (_) {} }
    const queueBadge = document.getElementById('offlineQueueBadge');
      queueBadge.className = 'px-2.5 py-1 rounded-full font-bold ' + (online && qCount === 0 ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800');
      document.getElementById('offlineQueueBadge').textContent = 'طابور عدم الاتصال: ' + qCount; if (online && qCount === 0) queueBadge.textContent = 'متصل ومزامن';
      document.getElementById('statOfflineQueue').textContent = String(qCount);
      document.getElementById('syncQueueBtn').classList.toggle('hidden', qCount === 0 || !online);
    }

    async function enqueueOffline(kind, table, payload) {
      if (!offlineDB) return false;
      await offlineDB.queue.add({ kind, table, payload, created_at: new Date().toISOString() });
      await updateNetAndQueueUI();
      return true;
    }

    async function flushOfflineQueue(manual) {
      if (!offlineDB || !sb || !navigator.onLine) return;
      const items = await offlineDB.queue.toArray();
      if (!items.length) return;
      for (const item of items) {
        try {
          if (item.kind === 'insert') {
            const { error } = await sb.from(item.table).insert(item.payload);
            if (error) continue;
          }
          await offlineDB.queue.delete(item.id);
        } catch (_) {}
      }
      await updateNetAndQueueUI();
      await loadBenCloud();
      if (manual) showRegFeedback('تمت مزامنة السجلات المحفوظة في طابور Dexie.js بنجاح.', true);
    }

async function loadBenCloud() {
      if (!sb || !navigator.onLine) {
        renderDisplacedTicker();
        updateStats();
        return;
      }
      try {
        const { data: bens } = await sb.from('beneficiaries').select('*').order('created_at', { ascending: false }).limit(500);
        const { data: piis } = await sb.from('beneficiary_pii').select('*').limit(500);
        const pMap = {};
        (piis || []).forEach(p => { if (p.beneficiary_ref) pMap[p.beneficiary_ref] = p; });
        benState.piiMap = pMap;
        benState.list = (bens || []).map(b => {
          const p = pMap[b.beneficiary_ref] || {};
          return { ...b, head_name: p.head_name || b.head_name || '', whatsapp_number: p.whatsapp_number || b.whatsapp_number || '', whatsapp_consent: p.whatsapp_consent !== false };
        });
      } catch (err) {
        console.warn('loadBenCloud error:', err);
      }
      renderDisplacedTicker();
      updateStats();
      renderRegistryView();
      renderAdminViews();
    }
