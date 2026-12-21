(function initJusoorOfficeAssistant() {
  'use strict';
  const departments = {
    GATE: { title: 'بوابة جسور', staff: 'مساعد الاستقبال الرقمي' },
    'OPS-01': { title: 'مكتب العمليات', staff: 'مساعد العمليات الرقمي' },
    'UX-02': { title: 'مكتب تجربة الزائر', staff: 'مساعد تجربة الزائر' },
    'DATA-03': { title: 'مكتب البيانات والخصوصية', staff: 'مساعد البيانات والخصوصية' },
    'REV-04': { title: 'مكتب الشراكات والشفافية', staff: 'مساعد الشراكات والشفافية' },
    'FIELD-05': { title: 'مكتب الاستجابة الميدانية', staff: 'مساعد الاستجابة الميدانية' },
    'QA-06': { title: 'مكتب الجودة والمتابعة', staff: 'مساعد الجودة والمتابعة' }
  };
  const root = document.getElementById('jusoor-ai-assistant');
  if (!root) return;
  const title = root.querySelector('[data-ai-title]');
  const subtitle = root.querySelector('[data-ai-subtitle]');
  const messages = root.querySelector('[data-ai-messages]');
  const startButton = root.querySelector('[data-ai-start]');
  const status = root.querySelector('[data-ai-status]');
  const form = root.querySelector('[data-ai-form]');
  const input = root.querySelector('[data-ai-input]');
  const sendButton = root.querySelector('[data-ai-send]');
  const closeButton = root.querySelector('[data-ai-close]');
  const quickRegister = root.querySelector('[data-ai-register]');
  const quickTrack = root.querySelector('[data-ai-track]');
  let activeDepartment = 'GATE';
  let sessionReady = false;
  let sending = false;

  function appendMessage(kind, value) {
    const item = document.createElement('div');
    item.className = 'jusoor-ai-message jusoor-ai-message--' + kind;
    item.textContent = String(value || '');
    messages.appendChild(item);
    messages.scrollTop = messages.scrollHeight;
  }

  function setComposerEnabled(enabled) {
    input.disabled = !enabled;
    sendButton.disabled = !enabled || sending;
    form.hidden = !enabled;
    startButton.hidden = enabled;
  }

  function openAssistant(departmentId) {
    if (!departments[departmentId]) return;
    activeDepartment = departmentId;
    startButton.disabled = false;
    const department = departments[departmentId];
    title.textContent = department.title;
    subtitle.textContent = department.staff + ' — مساعد رقمي، وليس موظفاً بشرياً متصلاً.';
    messages.replaceChildren();
    appendMessage('assistant', 'أهلاً بك. أستطيع شرح خدمات جسور وإرشادك إلى المكتب المناسب. لا أستطيع الاطلاع على طلبك الشخصي أو تغيير حالته.');
    status.textContent = 'ابدأ جلسة ضيف مجهولة لتشغيل المساعد الذكي.';
    root.hidden = false;
    root.setAttribute('aria-hidden', 'false');
    const getSession = window.jusoorSupabase?.auth?.getSession;
    if (typeof getSession === 'function') {
      window.jusoorSupabase.auth.getSession().then(({ data }) => {
        if (data?.session?.access_token) {
          sessionReady = true;
          status.textContent = 'الجلسة جاهزة. لا ترسل بيانات شخصية في المحادثة.';
          setComposerEnabled(true);
        }
      }).catch(() => {});
    }
    closeButton.focus();
  }

  function closeAssistant() {
    root.hidden = true;
    root.setAttribute('aria-hidden', 'true');
    messages.replaceChildren();
    input.value = '';
    sessionReady = false;
    sending = false;
    setComposerEnabled(false);
  }

  async function startGuestSession() {
    const client = window.jusoorSupabase;
    if (!client?.auth) {
      status.textContent = 'تعذر الاتصال بخدمة الدخول الآمن. استخدم أزرار التسجيل والمتابعة.';
      return;
    }
    startButton.disabled = true;
    status.textContent = 'جارٍ تجهيز جلسة ضيف آمنة...';
    try {
      const { data: current } = await client.auth.getSession();
      let session = current?.session;
      if (!session?.access_token) {
        const { data, error } = await client.auth.signInAnonymously();
        if (error) throw error;
        session = data?.session;
      }
      if (!session?.access_token) throw new Error('SESSION_NOT_CREATED');
      sessionReady = true;
      status.textContent = 'الجلسة جاهزة. لا ترسل أسماء أو أرقام أو رموز متابعة هنا.';
      setComposerEnabled(true);
      input.focus();
    } catch (_) {
      status.textContent = 'جلسة الضيف غير مفعّلة أو تعذر إنشاؤها. يمكن استخدام التسجيل والمتابعة من الأزرار أدناه.';
      startButton.disabled = false;
    }
  }

  async function sendMessage(event) {
    event.preventDefault();
    const message = input.value.trim();
    const client = window.jusoorSupabase;
    if (!message || !sessionReady || sending || !client?.functions) return;
    if (message.length > 900) {
      status.textContent = 'اختصر سؤالك إلى 900 حرف كحد أقصى.';
      return;
    }
    appendMessage('user', message);
    input.value = '';
    sending = true;
    sendButton.disabled = true;
    status.textContent = 'المساعد يجهّز الرد...';
    try {
      const { data, error } = await client.functions.invoke('jusoor-ai-chat', {
        body: { department: activeDepartment, message: message }
      });
      if (error || !data?.reply) throw error || new Error('EMPTY_REPLY');
      appendMessage('assistant', data.reply);
      status.textContent = 'تم الرد. للمعلومات الشخصية استخدم نموذج جسور الآمن.';
    } catch (_) {
      appendMessage('assistant', 'تعذر تشغيل المساعد الآن. يمكنك متابعة التسجيل أو طلبك من الخدمات الآمنة داخل الموقع.');
      status.textContent = 'الخدمة غير متاحة مؤقتاً.';
    } finally {
      sending = false;
      sendButton.disabled = false;
    }
  }

  function openRegistration() {
    closeAssistant();
    if (typeof window.switchTab === 'function') window.switchTab('register');
    const formElement = document.getElementById('displacedRegForm');
    if (formElement) formElement.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  function openTracking() {
    closeAssistant();
    const trackTab = document.querySelector('#jusoor-portal-v2 [data-portal-tab="track"]');
    if (trackTab) {
      trackTab.click();
      document.getElementById('jusoor-portal-v2')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      return;
    }
    if (typeof window.switchTab === 'function') window.switchTab('registry');
  }

  startButton.addEventListener('click', startGuestSession);
  closeButton.addEventListener('click', closeAssistant);
  form.addEventListener('submit', sendMessage);
  quickRegister.addEventListener('click', openRegistration);
  quickTrack.addEventListener('click', openTracking);
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && !root.hidden) closeAssistant();
  });

  const officeFrame = document.querySelector('#jusoor-3d-stage iframe');
  window.addEventListener('message', (event) => {
    if (event.origin !== window.location.origin || event.source !== officeFrame?.contentWindow) return;
    const message = event.data;
    if (!message || message.type !== 'JUSOOR_OPEN_ASSISTANT') return;
    openAssistant(message.department);
  });

  const requestedDepartment = new URLSearchParams(window.location.search).get('assistant');
  if (requestedDepartment && departments[requestedDepartment]) {
    window.addEventListener('DOMContentLoaded', () => openAssistant(requestedDepartment), { once: true });
  }
  setComposerEnabled(false);
})();
