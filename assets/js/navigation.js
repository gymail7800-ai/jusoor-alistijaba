function switchTab(tab) {
  const allowedTabs = ['register', 'registry', 'admin'];
  if (!allowedTabs.includes(tab)) return;

  document.querySelectorAll('.view').forEach(view => {
    view.classList.add('hidden');
    view.setAttribute('aria-hidden', 'true');
  });

  const activeView = document.getElementById('view-' + tab);
  if (activeView) {
    activeView.classList.remove('hidden');
    activeView.setAttribute('aria-hidden', 'false');
  }

  document.querySelectorAll('.tab-btn').forEach(button => {
    const active = button.dataset.tab === tab;
    button.setAttribute('aria-pressed', String(active));
    button.className = 'tab-btn px-4 py-2 rounded-xl text-sm font-bold ' +
      (active ? 'bg-emerald-600 text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200');
  });

  document.body.dataset.activeSection = tab;
  const stage = document.getElementById('jusoor-3d-stage');
  if (stage) stage.dataset.activeSection = tab;

  if (tab === 'registry') {
    initMap();
    renderRegistryView();
    setTimeout(() => { if (benState.map) benState.map.invalidateSize(); }, 120);
  }
  if (tab === 'admin') renderAdminViews();
}

document.addEventListener('DOMContentLoaded', () => {
  const connection = navigator.connection || navigator.mozConnection || navigator.webkitConnection;
  const lowMemory = Number(navigator.deviceMemory || 0) > 0 && Number(navigator.deviceMemory) <= 2;
  const narrowScreen = window.matchMedia('(max-width: 360px)').matches;
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const saveData = Boolean(connection && connection.saveData);
  if (lowMemory || narrowScreen || reducedMotion || saveData) {
    const frame = document.querySelector('#jusoor-3d-stage iframe');
    if (frame) {
      frame.removeAttribute('src');
      frame.loading = 'lazy';
      document.body.classList.add('jusoor-lite-mode');
    }
  }
});
