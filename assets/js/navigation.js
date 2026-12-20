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
    button.setAttribute('aria-selected', String(active));
    button.setAttribute('tabindex', active ? '0' : '-1');
    button.className = 'tab-btn px-4 py-2 rounded-xl text-sm font-bold ' +
      (active ? 'bg-emerald-600 text-white' : 'bg-slate-100 text-slate-700 hover:bg-slate-200');
  });

  document.body.dataset.activeSection = tab;
  document.body.classList.add('jusoor-panel-open');
  document.body.classList.remove('jusoor-ticker-open');
  document.querySelectorAll('#jusoorOpsHud [data-tab]').forEach(button => {
    button.dataset.active = String(button.dataset.tab === tab);
    button.setAttribute('aria-pressed', button.dataset.tab === tab ? 'true' : 'false');
  });
  const stage = document.getElementById('jusoor-3d-stage');
  if (stage) stage.dataset.activeSection = tab;

  if (tab === 'registry') {
    initMap();
    renderRegistryView();
    setTimeout(() => { if (benState.map) benState.map.invalidateSize(); }, 120);
  }
  if (tab === 'admin') renderAdminViews();
}

document.addEventListener('keydown', event => {
  const button = event.target?.closest?.('.tab-btn');
  if (!button) return;
  if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
  const buttons = Array.from(document.querySelectorAll('.tab-btn'));
  const currentIndex = buttons.indexOf(button);
  if (currentIndex < 0 || !buttons.length) return;
  event.preventDefault();
  const rtl = document.documentElement?.dir === 'rtl';
  let nextIndex = currentIndex;
  if (event.key === 'Home') nextIndex = 0;
  else if (event.key === 'End') nextIndex = buttons.length - 1;
  else {
    const forward = rtl ? event.key === 'ArrowLeft' : event.key === 'ArrowRight';
    nextIndex = (currentIndex + (forward ? 1 : -1) + buttons.length) % buttons.length;
  }
  const nextButton = buttons[nextIndex];
  switchTab(nextButton.dataset.tab);
  nextButton.focus();
});

document.addEventListener('DOMContentLoaded', () => {
  // The embedded office is the primary visual navigation surface.
  const officeFrame = document.querySelector('#jusoor-3d-stage iframe');

  // Floating operations HUD; section content opens only on demand.
  const mainContent = document.getElementById('mainContent');
  if (mainContent && !document.getElementById('jusoorPanelClose')) {
    const closeButton = document.createElement('button');
    closeButton.id = 'jusoorPanelClose';
    closeButton.type = 'button';
    closeButton.textContent = '× إغلاق النافذة والعودة للمكتب';
    closeButton.setAttribute('aria-label', 'إغلاق نافذة القسم والعودة إلى المكتب');
    closeButton.addEventListener('click', () => {
      document.body.classList.remove('jusoor-panel-open');
      document.body.classList.remove('jusoor-ticker-open');
    });
    mainContent.prepend(closeButton);
  }

  if (!document.getElementById('jusoorOpsHud')) {
    const hud = document.createElement('nav');
    hud.id = 'jusoorOpsHud';
    hud.setAttribute('aria-label', 'اختصارات مركز عمليات جسور');
    [
      ['register', 'التسجيل'],
      ['registry', 'السجل والخريطة'],
      ['admin', 'الإدارة']
    ].forEach(([tab, label]) => {
      const button = document.createElement('button');
      button.type = 'button';
      button.dataset.tab = tab;
      button.textContent = label;
      button.addEventListener('click', () => switchTab(tab));
      hud.appendChild(button);
    });
    const tickerButton = document.createElement('button');
    tickerButton.type = 'button';
    tickerButton.textContent = 'لوحة الأثر';
    tickerButton.addEventListener('click', () => {
      document.body.classList.remove('jusoor-panel-open');
      document.body.classList.toggle('jusoor-ticker-open');
    });
    hud.appendChild(tickerButton);
    document.body.appendChild(hud);
  }
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
      document.body.classList.remove('jusoor-panel-open', 'jusoor-ticker-open');
    }
  });
  window.addEventListener('message', event => {
    if (event.origin !== window.location.origin || event.source !== officeFrame?.contentWindow) return;
    const message = event.data;
    if (!message || message.type !== 'JUSOOR_NAVIGATE') return;
    if (['register', 'registry', 'admin'].includes(message.tab)) switchTab(message.tab);
  });

  // Keep a usable, conventional navigation fallback when WebGL is unavailable.
  const probe = document.createElement('canvas');
  const hasWebGL = Boolean(probe.getContext('webgl') || probe.getContext('experimental-webgl'));
  if (!hasWebGL) document.body.classList.add('jusoor-no-3d');

  const initialTab = document.body.dataset.activeSection || 'register';
  document.querySelectorAll('.view').forEach(view => {
    view.setAttribute('aria-hidden', String(view.id !== 'view-' + initialTab));
  });
  document.querySelectorAll('.tab-btn').forEach(button => {
    const active = button.dataset.tab === initialTab;
    button.setAttribute('aria-pressed', String(active));
    button.setAttribute('aria-selected', String(active));
    button.setAttribute('tabindex', active ? '0' : '-1');
  });
  document.body.dataset.activeSection = initialTab;

  const connection = navigator.connection || navigator.mozConnection || navigator.webkitConnection;
  const lowMemory = Number(navigator.deviceMemory || 0) > 0 && Number(navigator.deviceMemory) <= 2;
  const narrowScreen = window.matchMedia('(max-width: 360px)').matches;
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const saveData = Boolean(connection && connection.saveData);
  const slowNetwork = Boolean(connection && ['slow-2g', '2g'].includes(connection.effectiveType));
  if (lowMemory || narrowScreen || reducedMotion || saveData || slowNetwork) {
    const frame = document.querySelector('#jusoor-3d-stage iframe');
    if (frame) {
      frame.removeAttribute('src');
      frame.loading = 'lazy';
      document.body.classList.add('jusoor-lite-mode');
    }
  }
});
