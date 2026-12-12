function switchTab(tab) {
      document.querySelectorAll('.view').forEach(v => v.classList.add('hidden'));
      const el = document.getElementById('view-' + tab);
      if (el) el.classList.remove('hidden');
      document.querySelectorAll('.tab-btn').forEach(b => {
        const active = b.dataset.tab === tab;
        b.className = 'tab-btn px-4 py-2 rounded-xl text-sm font-bold ' + (active ? 'bg-emerald-600 text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200');
      });
      if (tab === 'registry') {
        initMap();
        renderRegistryView();
        setTimeout(() => { if (benState.map) benState.map.invalidateSize(); }, 120);
      }
      if (tab === 'admin') renderAdminViews();
    }