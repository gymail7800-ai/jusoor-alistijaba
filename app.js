/*
 * جسور — المقر المجتمعي الافتراضي (مأرب)
 * ملف قابل للتعديل المباشر:
 * 1) إعدادات البريد (FormSubmit.co)
 * 2) بيانات المكاتب والأوراق (بدون مجسمات موظفين)
 * 3) مشهد Three.js ثلاثي الأبعاد مع بوابة تفاعلية وتصادمات وتحكم جوال
 */

(() => {
  'use strict';

  /* ===== 1. إعدادات الإرسال الإلكتروني =====
   * غيّر LIVE_EMAIL_ENABLED إلى true بعد رفع الموقع على نطاقه النهائي
   * وتفعيل رابط FormSubmit عبر رسالة التأكيد الأولى في بريدك.
   * بعد التفعيل يمكنك استبدال البريد بالرابط المُرمَّز الذي يرسله FormSubmit.
   */
  const EMAIL_CONFIG = {
    LIVE_EMAIL_ENABLED: true,
    ENDPOINT: 'https://formsubmit.co/ajax/ghlamjwjy@gmail.com',
    TIMEZONE: 'Asia/Aden (UTC+3 - Marib)'
  };

  /* ===== 2. تعريف محطات ومكاتب المقر (أوراق فقط بدون مجسمات موظفين) ===== */
  const STATIONS = {
    reception: {
      id: 'reception',
      label: 'بهو الاستقبال',
      actionText: 'تعبئة استمارة التسجيل',
      paperTitle: 'استمارة تسجيل طلب',
      paperSub: 'الاسم • الخدمة • رقم تواصل',
      folderColor: 0x0d3c3b,
      formType: 'طلب مساعدة — بهو الاستقبال',
      description: 'أمامك استمارة بهو الاستقبال لتقديم طلب مساعدة أو تسجيل احتياج أسرة نازحة. انقر لفتح النموذج الموحّد.',
      pos: { x: 0, z: -2.6 },
      cam: { x: 0, y: 1.65, z: 2.0, yaw: 0, pitch: -0.05 },
      collider: { minX: -1.45, maxX: 1.45, minZ: -3.35, maxZ: -1.85 }
    },
    tracking: {
      id: 'tracking',
      label: 'مكتب المتابعة',
      actionText: 'فتح ملف المتابعة',
      paperTitle: 'ملف متابعة الطلب',
      paperSub: 'استعلام • رد • توضيح',
      folderColor: 0x7c4d35,
      formType: 'متابعة طلب — مكتب المتابعة',
      description: 'أمامك ملفات مكتب المتابعة للاستعلام عن طلب سابق أو إرسال توضيح إضافي للفريق المختص.',
      pos: { x: -4.8, z: -1.4 },
      cam: { x: -1.6, y: 1.65, z: 1.2, yaw: 0.72, pitch: -0.05 },
      collider: { minX: -6.0, maxX: -3.6, minZ: -2.5, maxZ: -0.3 }
    },
    gallery: {
      id: 'gallery',
      label: 'جدار الشفافية 3:4',
      actionText: 'قراءة تفاصيل الشفافية',
      paperTitle: 'ملف الشفافية العامة',
      paperSub: 'مؤشرات عامة فقط',
      folderColor: 0xc9974c,
      formType: 'تواصل واستفسار — ركن الدعم',
      description: 'لوحات عمودية (3:4) مخصصة لعرض الإرشادات العامة والقصص المصرح بنشرها فقط دون كشف بيانات شخصية.',
      pos: { x: 0, z: -6.9 },
      cam: { x: 0, y: 1.72, z: -3.0, yaw: 0, pitch: 0.04 },
      collider: null
    },
    support: {
      id: 'support',
      label: 'ركن الدعم والتواصل',
      actionText: 'فتح نموذج التواصل',
      paperTitle: 'دليل الدعم والتواصل',
      paperSub: 'استفسار • مراجعة بشرية',
      folderColor: 0x2c5c66,
      formType: 'تواصل واستفسار — ركن الدعم',
      description: 'أمامك أوراق ركن الدعم والتواصل لإرسال رسالة مباشرة لفريق جسور أو طلب متابعة بشرية.',
      pos: { x: 4.8, z: -1.4 },
      cam: { x: 1.6, y: 1.65, z: 1.2, yaw: -0.72, pitch: -0.05 },
      collider: { minX: 3.6, maxX: 6.0, minZ: -2.5, maxZ: -0.3 }
    },
    admin: {
      id: 'admin',
      label: 'بوابة الموظفين',
      actionText: 'معلومات البوابة الداخلية',
      paperTitle: 'سجل الإدارة المحمي',
      paperSub: 'صلاحيات داخلية فقط',
      folderColor: 0x4f3b63,
      formType: 'تواصل واستفسار — ركن الدعم',
      description: 'هذا المكتب مخصّص لفريق المراجعة الداخلية ويظل مفصولًا عن استمارات الزوار العامة لحماية الخصوصية.',
      pos: { x: 4.2, z: 3.2 },
      cam: { x: 1.2, y: 1.65, z: 4.2, yaw: -1.16, pitch: -0.04 },
      collider: { minX: 3.0, maxX: 5.4, minZ: 2.1, maxZ: 4.3 }
    }
  };

  /* ===== 3. واجهة الصفحة والنموذج الموحّد ===== */
  const yearEl = document.getElementById('year');
  if (yearEl) yearEl.textContent = String(new Date().getFullYear());

  const menuToggle = document.getElementById('menuToggle');
  const mainNav = document.querySelector('.main-nav');
  if (menuToggle && mainNav) {
    menuToggle.addEventListener('click', () => {
      const open = mainNav.classList.toggle('open');
      menuToggle.setAttribute('aria-expanded', String(open));
    });
    mainNav.querySelectorAll('a').forEach((a) => {
      a.addEventListener('click', () => {
        mainNav.classList.remove('open');
        menuToggle.setAttribute('aria-expanded', 'false');
      });
    });
  }

  function openConventionalForm(formType) {
    const sel = document.getElementById('reqType');
    const subj = document.getElementById('hiddenSubject');
    if (sel && formType) {
      sel.value = formType;
      if (subj) subj.value = formType;
    }
    const target = document.getElementById('request');
    if (target) target.scrollIntoView({ behavior: 'smooth', block: 'start' });
    const nameInput = document.getElementById('reqName');
    if (nameInput) setTimeout(() => nameInput.focus(), 450);
  }

  document.querySelectorAll('[data-open-form]').forEach((btn) => {
    btn.addEventListener('click', () => openConventionalForm(btn.dataset.openForm));
  });

  const unifiedForm = document.getElementById('unifiedForm');
  const reqTypeEl = document.getElementById('reqType');
  const hiddenSubjectEl = document.getElementById('hiddenSubject');
  const submitBtn = document.getElementById('submitBtn');
  const feedbackEl = document.getElementById('formFeedback');
  let isSending = false;

  if (reqTypeEl && hiddenSubjectEl) {
    reqTypeEl.addEventListener('change', () => {
      hiddenSubjectEl.value = reqTypeEl.value;
    });
  }

  if (unifiedForm) {
    unifiedForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (isSending) return;

      const name = document.getElementById('reqName').value.trim();
      const email = document.getElementById('reqEmail').value.trim();
      const details = document.getElementById('reqDetails').value.trim();
      const reqType = reqTypeEl.value;
      const area = document.getElementById('reqArea').value.trim();
      const when = document.getElementById('reqWhen').value;

      if (!name || !email || !details) {
        feedbackEl.className = 'form-feedback err';
        feedbackEl.textContent = 'يرجى تعبئة الاسم والبريد الإلكتروني وتفاصيل الطلب قبل الإرسال.';
        return;
      }
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
        feedbackEl.className = 'form-feedback err';
        feedbackEl.textContent = 'يرجى إدخال عنوان بريد إلكتروني صحيح حتى يتمكن الفريق من الرد عليك.';
        return;
      }

      isSending = true;
      submitBtn.disabled = true;
      submitBtn.textContent = 'جارٍ الإرسال...';
      feedbackEl.className = 'form-feedback';

      const payload = {
        نوع_الطلب: reqType,
        الاسم: name,
        email,
        _replyto: email,
        _subject: `${reqType} — ${name}`,
        _template: 'table',
        المنطقة: area || 'غير محددة',
        وقت_التواصل_المفضل: when ? `${when} (${EMAIL_CONFIG.TIMEZONE})` : 'غير محدد',
        التفاصيل: details
      };

      if (!EMAIL_CONFIG.LIVE_EMAIL_ENABLED) {
        // Safe simulation while inbox activation on live domain is pending
        setTimeout(() => {
          feedbackEl.className = 'form-feedback ok';
          feedbackEl.textContent = `معاينة تجريبية ناجحة: تم تجهيز رسالة «${payload._subject}» بتوقيت مأرب (Asia/Aden · UTC+3). لم يُرسل بريد حقيقي بعد لأن التفعيل الحي بانتظار رفع الموقع وتأكيد صندوق الوارد.`;
          isSending = false;
          submitBtn.disabled = false;
          submitBtn.textContent = 'إرسال الطلب';
        }, 450);
        return;
      }

    try {
const fd = new FormData();
Object.entries(payload).forEach(([k, v]) => fd.append(k, String(v)));
fd.append('_url', window.location.href);
const res = await fetch(EMAIL_CONFIG.ENDPOINT, {
method: 'POST',
headers: { Accept: 'application/json' },
body: fd
});
const data = await res.json().catch(() => ({}));
if (!res.ok || data.success === 'false' || data.success === false) {
const msg = String(data.message || '');
if (msg.toLowerCase().includes('activation')) {
feedbackEl.className = 'form-feedback ok';
feedbackEl.textContent = 'تم إرسال رسالة التفعيل إلى بريد الاستقبال المعتمد. يرجى فتح البريد (والرسائل غير المرغوب فيها) والضغط على Activate Form.';
return;
}
throw new Error(msg || 'network_error');
}
feedbackEl.className = 'form-feedback ok';
feedbackEl.textContent = 'تم استلام طلبك بنجاح. سيتواصل معك فريق جسور للرد والتأكيد عبر بريدك الإلكتروني.';
unifiedForm.reset();
} catch (err) {
feedbackEl.className = 'form-feedback err';
feedbackEl.textContent = 'تعذّر إرسال الطلب مؤقتًا (' + (err && err.message ? err.message : 'network') + '). احتفظنا ببياناتك في الحقول، يمكنك المحاولة مجددًا.';
} finally {
        isSending = false;
        submitBtn.disabled = false;
        submitBtn.textContent = 'إرسال الطلب';
      }
    });
  }

  /* ===== 4. بيئة Three.js التفاعلية ثلاثية الأبعاد ===== */
  const vrShell = document.getElementById('vrShell');
  const vrMount = document.getElementById('vrMount');
  const vrRoomLabel = document.getElementById('vrRoomLabel');
  const vrDoorBtn = document.getElementById('vrDoorBtn');
  const vrContext = document.getElementById('vrContext');
  const vrContextText = document.getElementById('vrContextText');
  const vrContextAction = document.getElementById('vrContextAction');
  const vrPause = document.getElementById('vrPause');
  const vrFloorplanPanel = document.getElementById('vrFloorplanPanel');
  const vrDeskPanel = document.getElementById('vrDeskPanel');
  const vrFallback = document.getElementById('vrFallback');

  let scene, camera, renderer, raycaster, pointer;
  let initialized = false;
  let vrOpen = false;
  let paused = false;
  let panelOpen = false;
  let rafId = null;
  let lastTime = 0;

  let leftDoor, rightDoor;
  let doorOpen = false;
  let doorProgress = 0;

  let camPos = { x: 0, y: 1.72, z: 12.8 };
  let camYaw = 0;
  let camPitch = 0;
  let moveTarget = null;
  let activeStationId = 'reception';
  let nearStationId = null;

  const paperMarkers = [];
  const clickableTargets = [];
  const keys = {};
  const joy = { active: false, dx: 0, dy: 0 };
  const drag = { active: false, lx: 0, ly: 0, moved: false };

  function makeCanvasTex(title, sub, bg, fg, isPaper = false) {
    const c = document.createElement('canvas');
    c.width = 512;
    c.height = isPaper ? 640 : 256;
    const ctx = c.getContext('2d');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, c.width, c.height);
    ctx.strokeStyle = fg;
    ctx.lineWidth = isPaper ? 10 : 8;
    ctx.strokeRect(14, 14, c.width - 28, c.height - 28);
    ctx.textAlign = 'center';
    ctx.fillStyle = isPaper ? '#14201f' : fg;
    ctx.font = `bold ${isPaper ? 38 : 42}px sans-serif`;
    ctx.fillText(title, c.width / 2, isPaper ? 96 : 112);
    ctx.fillStyle = isPaper ? '#6b4e1e' : '#f4eee2';
    ctx.font = '24px sans-serif';
    ctx.fillText(sub, c.width / 2, isPaper ? 148 : 168);
    if (isPaper) {
      for (let y = 220; y <= 500; y += 56) {
        ctx.fillStyle = '#0d3c3b';
        ctx.fillRect(c.width - 78, y - 22, 24, 24);
        ctx.strokeStyle = '#c8bfb0';
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.moveTo(64, y);
        ctx.lineTo(c.width - 96, y);
        ctx.stroke();
      }
      ctx.fillStyle = '#6b4e1e';
      ctx.font = '22px sans-serif';
      ctx.fillText('اضغط لفتح الاستمارة', c.width / 2, 578);
    }
    return new THREE.CanvasTexture(c);
  }

  const THREE_CDNS = [
    'https://cdn.jsdelivr.net/npm/three@0.128.0/build/three.min.js',
    'https://unpkg.com/three@0.128.0/build/three.min.js',
    'https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js'
  ];

  function loadThreeFromFallbacks() {
    if (typeof window.THREE !== 'undefined') return Promise.resolve(true);
    return new Promise((resolve) => {
      let idx = 0;
      function tryNext() {
        if (typeof window.THREE !== 'undefined') return resolve(true);
        if (idx >= THREE_CDNS.length) return resolve(false);
        const sc = document.createElement('script');
        sc.src = THREE_CDNS[idx++];
        sc.async = true;
        sc.onload = () => resolve(typeof window.THREE !== 'undefined');
        sc.onerror = tryNext;
        document.head.appendChild(sc);
      }
      tryNext();
    });
  }

  function showFallbackReason(msg) {
    vrFallback.hidden = false;
    const pEl = vrFallback.querySelector('p');
    if (pEl && msg) pEl.textContent = msg;
  }

  function createSafeRenderer() {
    const configs = [
      { antialias: true, powerPreference: 'default' },
      { antialias: false, powerPreference: 'default' },
      { antialias: false, failIfMajorPerformanceCaveat: false }
    ];
    for (const cfg of configs) {
      try {
        return new THREE.WebGLRenderer(cfg);
      } catch (e) {}
    }
    return null;
  }

  function buildScene() {
    if (typeof window.THREE === 'undefined') {
      showFallbackReason('تعذّر تحميل محرّك 3D من الشبكة. تأكد من اتصالك بالإنترنت أو جرّب إعادة التحميل، ويمكنك استخدام جميع الخدمات عبر الصفحة التقليدية.');
      return false;
    }
    renderer = createSafeRenderer();
    if (!renderer) {
      showFallbackReason('المتصفح الحالي عطّل WebGL أو لا يدعم الرسوم ثلاثية الأبعاد. يمكنك تفعيل تسريع الرسوم في إعدادات Chrome أو استخدام الصفحة التقليدية.');
      return false;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.0));
    renderer.setSize(window.innerWidth, window.innerHeight);
    vrMount.innerHTML = '';
    vrMount.appendChild(renderer.domElement);

    scene = new THREE.Scene();
    scene.background = new THREE.Color(0xdec5a0);
    scene.fog = new THREE.Fog(0xdec5a0, 18, 48);

    camera = new THREE.PerspectiveCamera(60, window.innerWidth / window.innerHeight, 0.1, 90);
    raycaster = new THREE.Raycaster();
    pointer = new THREE.Vector2();

    // Balanced warm daylight
    scene.add(new THREE.HemisphereLight(0xfff6e5, 0x7d6546, 0.95));
    const sun = new THREE.DirectionalLight(0xffe1b3, 0.8);
    sun.position.set(10, 14, 14);
    scene.add(sun);
    const hallGlow = new THREE.PointLight(0xffcb80, 0.55, 18);
    hallGlow.position.set(0, 4.4, -1.5);
    scene.add(hallGlow);

    // Exterior courtyard
    const extGround = new THREE.Mesh(
      new THREE.PlaneGeometry(60, 60),
      new THREE.MeshLambertMaterial({ color: 0xd7b98f })
    );
    extGround.rotation.x = -Math.PI / 2;
    extGround.position.y = -0.02;
    scene.add(extGround);

    const walkway = new THREE.Mesh(
      new THREE.PlaneGeometry(3.4, 9.2),
      new THREE.MeshLambertMaterial({ color: 0xefe5d1 })
    );
    walkway.rotation.x = -Math.PI / 2;
    walkway.position.set(0, 0.005, 12.2);
    scene.add(walkway);

    // Palms framing the entrance
    [-4.3, 4.3].forEach((px) => {
      const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.28, 3.8, 8), new THREE.MeshLambertMaterial({ color: 0x6b4b2a }));
      trunk.position.set(px, 1.9, 10.6);
      scene.add(trunk);
      const crown = new THREE.Mesh(new THREE.DodecahedronGeometry(1.15, 0), new THREE.MeshLambertMaterial({ color: 0x2f5e3e }));
      crown.position.set(px, 4.1, 10.6);
      scene.add(crown);
    });

    // Interior floor & emerald-gold runner
    const floor = new THREE.Mesh(new THREE.PlaneGeometry(16, 16), new THREE.MeshLambertMaterial({ color: 0xe9dec8 }));
    floor.rotation.x = -Math.PI / 2;
    scene.add(floor);

    const trim = new THREE.Mesh(new THREE.PlaneGeometry(2.9, 14.4), new THREE.MeshLambertMaterial({ color: 0xc9974c }));
    trim.rotation.x = -Math.PI / 2;
    trim.position.set(0, 0.008, 0);
    scene.add(trim);

    const runner = new THREE.Mesh(new THREE.PlaneGeometry(2.5, 14.2), new THREE.MeshLambertMaterial({ color: 0x0d3c3b }));
    runner.rotation.x = -Math.PI / 2;
    runner.position.set(0, 0.012, 0);
    scene.add(runner);

    // Limestone walls
    const wallMat = new THREE.MeshLambertMaterial({ color: 0xd9c29e });
    const backWall = new THREE.Mesh(new THREE.BoxGeometry(16.2, 6.4, 0.45), wallMat);
    backWall.position.set(0, 3.2, -8);
    scene.add(backWall);

    const leftWall = new THREE.Mesh(new THREE.BoxGeometry(0.45, 6.4, 16.2), wallMat);
    leftWall.position.set(-8, 3.2, 0);
    scene.add(leftWall);

    const rightWall = new THREE.Mesh(new THREE.BoxGeometry(0.45, 6.4, 16.2), wallMat);
    rightWall.position.set(8, 3.2, 0);
    scene.add(rightWall);

    // Front facade with hinged double doors
    const fLeft = new THREE.Mesh(new THREE.BoxGeometry(6.2, 6.4, 0.55), wallMat);
    fLeft.position.set(-5.0, 3.2, 8);
    scene.add(fLeft);
    const fRight = new THREE.Mesh(new THREE.BoxGeometry(6.2, 6.4, 0.55), wallMat);
    fRight.position.set(5.0, 3.2, 8);
    scene.add(fRight);
    const fHead = new THREE.Mesh(new THREE.BoxGeometry(3.8, 2.2, 0.6), wallMat);
    fHead.position.set(0, 5.3, 8);
    scene.add(fHead);

    const extSign = new THREE.Mesh(
      new THREE.PlaneGeometry(4.2, 1.3),
      new THREE.MeshBasicMaterial({ map: makeCanvasTex('مقر جسور', 'مأرب · اضغط Space لفتح البوابة', '#0d3c3b', '#e6bc75') })
    );
    extSign.position.set(0, 5.2, 8.32);
    scene.add(extSign);

    const doorMat = new THREE.MeshLambertMaterial({ color: 0x4f331c });
    leftDoor = new THREE.Group();
    leftDoor.position.set(-1.9, 0, 8);
    const ld = new THREE.Mesh(new THREE.BoxGeometry(1.88, 4.15, 0.16), doorMat);
    ld.position.set(0.94, 2.08, 0);
    ld.userData = { isDoor: true };
    leftDoor.add(ld);
    clickableTargets.push(ld);
    scene.add(leftDoor);

    rightDoor = new THREE.Group();
    rightDoor.position.set(1.9, 0, 8);
    const rd = new THREE.Mesh(new THREE.BoxGeometry(1.88, 4.15, 0.16), doorMat);
    rd.position.set(-0.94, 2.08, 0);
    rd.userData = { isDoor: true };
    rightDoor.add(rd);
    clickableTargets.push(rd);
    scene.add(rightDoor);

    // Ceiling & wood beams
    const ceiling = new THREE.Mesh(new THREE.PlaneGeometry(16.4, 16.4), new THREE.MeshLambertMaterial({ color: 0xcbb088, side: THREE.DoubleSide }));
    ceiling.rotation.x = Math.PI / 2;
    ceiling.position.y = 6.2;
    scene.add(ceiling);

    // Qamariya stained glass accents
    [0xc9974c, 0x0d3c3b].forEach((c, i) => {
      const q = new THREE.Mesh(new THREE.CircleGeometry(1.05, 20), new THREE.MeshBasicMaterial({ color: c }));
      q.position.set(i === 0 ? -4.5 : 4.5, 4.2, -7.72);
      scene.add(q);
    });

    // Transparency 3:4 Gallery Frames
    ['استقبال منظم', 'خصوصية كاملة', 'توقيت مأرب'].forEach((title, i) => {
      const frame = new THREE.Group();
      const outer = new THREE.Mesh(new THREE.BoxGeometry(1.65, 2.2, 0.12), new THREE.MeshLambertMaterial({ color: 0xc9974c }));
      frame.add(outer);
      const scr = new THREE.Mesh(
        new THREE.PlaneGeometry(1.48, 2.02),
        new THREE.MeshBasicMaterial({ map: makeCanvasTex(title, 'لوحة 3:4 • بيانات عامة', '#0d3c3b', '#e6bc75') })
      );
      scr.position.z = 0.07;
      frame.add(scr);
      frame.position.set((i - 1) * 2.05, 2.55, -7.55 + (i === 1 ? 0.14 : 0));
      frame.rotation.y = (1 - i) * 0.15;
      outer.userData = { stationId: 'gallery' };
      scr.userData = { stationId: 'gallery' };
      clickableTargets.push(outer, scr);
      scene.add(frame);
    });

    // Build all 4 desks with interactive Arabic papers (ZERO avatars!)
    buildDesk('reception', 0, -2.6, 0);
    buildDesk('tracking', -4.8, -1.4, Math.PI * 0.36);
    buildDesk('support', 4.8, -1.4, -Math.PI * 0.36);
    buildDesk('admin', 4.2, 3.2, -Math.PI * 0.65);

    bindEvents(renderer.domElement);
    buildFloorplan();
    window.addEventListener('resize', () => {
      if (!camera || !renderer) return;
      camera.aspect = window.innerWidth / window.innerHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(window.innerWidth, window.innerHeight);
    });

    initialized = true;
    return true;
  }

  function buildDesk(stationId, x, z, rotY) {
    const st = STATIONS[stationId];
    const g = new THREE.Group();
    g.position.set(x, 0, z);
    g.rotation.y = rotY;

    const base = new THREE.Mesh(new THREE.BoxGeometry(2.5, 0.9, 1.08), new THREE.MeshLambertMaterial({ color: 0x5c3c22 }));
    base.position.set(0, 0.45, 0);
    base.userData = { stationId };
    g.add(base);
    clickableTargets.push(base);

    const top = new THREE.Mesh(new THREE.BoxGeometry(2.65, 0.08, 1.2), new THREE.MeshLambertMaterial({ color: 0xf1e7d3 }));
    top.position.set(0, 0.94, 0);
    g.add(top);

    const sign = new THREE.Mesh(
      new THREE.PlaneGeometry(2.1, 0.72),
      new THREE.MeshBasicMaterial({ map: makeCanvasTex(st.label, 'انقر على الأوراق لاستيفاء المتطلبات', '#0d3c3b', '#e6bc75') })
    );
    sign.position.set(0, 2.5, -0.3);
    sign.userData = { stationId };
    g.add(sign);
    clickableTargets.push(sign);

    // Folder + Arabic form sheets + gold pen + pulsing marker
    const folder = new THREE.Mesh(new THREE.BoxGeometry(0.92, 0.025, 0.68), new THREE.MeshLambertMaterial({ color: st.folderColor }));
    folder.position.set(-0.28, 0.99, 0.02);
    folder.userData = { stationId };
    g.add(folder);
    clickableTargets.push(folder);

    const pTex = makeCanvasTex(st.paperTitle, st.paperSub, '#fbf6ec', '#c9974c', true);
    const sheet = new THREE.Mesh(new THREE.PlaneGeometry(0.56, 0.72), new THREE.MeshBasicMaterial({ map: pTex }));
    sheet.rotation.x = -Math.PI / 2;
    sheet.position.set(0.24, 1.0, 0.0);
    sheet.userData = { stationId };
    g.add(sheet);
    clickableTargets.push(sheet);

    const pen = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.012, 0.34, 8), new THREE.MeshLambertMaterial({ color: 0xdba94b }));
    pen.rotation.z = Math.PI / 2;
    pen.rotation.y = 0.35;
    pen.position.set(0.62, 1.0, 0.16);
    g.add(pen);

    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(0.32, 0.016, 8, 24),
      new THREE.MeshBasicMaterial({ color: 0xe6bc75, transparent: true, opacity: 0.8 })
    );
    ring.rotation.x = Math.PI / 2;
    ring.position.set(0.06, 1.24, 0);
    ring.userData = { stationId };
    g.add(ring);
    clickableTargets.push(ring);

    paperMarkers.push({ stationId, ring, phase: Math.random() * 6 });
    scene.add(g);
  }

  function buildFloorplan() {
    const grid = document.getElementById('vrFloorplanGrid');
    grid.innerHTML = '';
    Object.values(STATIONS).forEach((st) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'fp-btn';
      b.textContent = st.label;
      b.addEventListener('click', () => {
        vrFloorplanPanel.hidden = true;
        panelOpen = false;
        doorOpen = true;
        doorProgress = 1;
        moveTarget = { ...st.cam };
        activeStationId = st.id;
        vrRoomLabel.textContent = st.label;
      });
      grid.appendChild(b);
    });
  }

  function toggleDoor() {
    // Prevent door from closing through visitor
    const inDoorway = Math.abs(camPos.x) < 2.2 && camPos.z > 7.2 && camPos.z < 8.8;
    if (doorOpen && inDoorway) return;
    doorOpen = !doorOpen;
    vrDoorBtn.textContent = doorOpen ? 'إغلاق البوابة (Space)' : 'فتح البوابة (Space)';
  }

  function collides(nx, nz) {
    // Outer world bounds
    if (nx < -7.2 || nx > 7.2 || nz < -7.2 || nz > 14.5) return true;
    // Front wall with doorway
    if (nz > 7.45 && nz < 8.55) {
      const insideDoorWidth = Math.abs(nx) < 1.6;
      if (!insideDoorWidth || !doorOpen || doorProgress < 0.7) return true;
    }
    // Desk colliders
    for (const st of Object.values(STATIONS)) {
      const c = st.collider;
      if (c && nx > c.minX && nx < c.maxX && nz > c.minZ && nz < c.maxZ) return true;
    }
    return false;
  }

  function openDeskPanel(stationId) {
    const st = STATIONS[stationId];
    if (!st) return;
    activeStationId = stationId;
    panelOpen = true;
    if (document.pointerLockElement) document.exitPointerLock();
    document.getElementById('vrDeskTitle').textContent = st.paperTitle;
    document.getElementById('vrDeskText').textContent = st.description;
    vrDeskPanel.hidden = false;
  }

  function bindEvents(canvas) {
    canvas.addEventListener('pointerdown', (e) => {
      if (paused || panelOpen) return;
      drag.active = true;
      drag.lx = e.clientX;
      drag.ly = e.clientY;
      drag.moved = false;
    });
    window.addEventListener('pointermove', (e) => {
      if (paused || panelOpen) return;
      if (document.pointerLockElement === canvas) {
        camYaw -= e.movementX * 0.0028;
        camPitch = Math.max(-0.45, Math.min(0.45, camPitch - e.movementY * 0.0024));
        return;
      }
      if (!drag.active) return;
      const dx = e.clientX - drag.lx;
      const dy = e.clientY - drag.ly;
      if (Math.hypot(dx, dy) > 4) drag.moved = true;
      drag.lx = e.clientX;
      drag.ly = e.clientY;
      camYaw -= dx * 0.0052;
      camPitch = Math.max(-0.45, Math.min(0.45, camPitch - dy * 0.004));
      moveTarget = null;
    });
    window.addEventListener('pointerup', (e) => {
      if (drag.active && !drag.moved && e.target === canvas && !paused && !panelOpen) {
        pointer.x = (e.clientX / window.innerWidth) * 2 - 1;
        pointer.y = -(e.clientY / window.innerHeight) * 2 + 1;
        raycaster.setFromCamera(pointer, camera);
        const hits = raycaster.intersectObjects(clickableTargets, false);
        if (hits.length > 0) {
          const ud = hits[0].object.userData;
          if (ud.isDoor) toggleDoor();
          else if (ud.stationId) openDeskPanel(ud.stationId);
        }
      }
      drag.active = false;
    });

    window.addEventListener('keydown', (e) => {
      if (!vrOpen) return;
      if (e.code === 'Escape') {
        if (panelOpen) {
          vrDeskPanel.hidden = true;
          vrFloorplanPanel.hidden = true;
          panelOpen = false;
        } else {
          paused = !paused;
          vrPause.hidden = !paused;
          if (document.pointerLockElement) document.exitPointerLock();
        }
        return;
      }
      if (e.code === 'Space' && !panelOpen && !paused) {
        const distDoor = Math.hypot(camPos.x, camPos.z - 8);
        if (distDoor < 5.0) {
          e.preventDefault();
          toggleDoor();
        }
      }
      keys[e.code] = true;
    });
    window.addEventListener('keyup', (e) => { keys[e.code] = false; });

    // Mobile left-thumb joystick
    const joyEl = document.getElementById('vrJoystick');
    const knobEl = document.getElementById('vrJoystickKnob');
    const setJoy = (cx, cy) => {
      const r = joyEl.getBoundingClientRect();
      let dx = cx - (r.left + r.width / 2);
      let dy = cy - (r.top + r.height / 2);
      const max = 36;
      const d = Math.hypot(dx, dy);
      if (d > max) { dx = (dx / d) * max; dy = (dy / d) * max; }
      joy.dx = dx / max;
      joy.dy = dy / max;
      knobEl.style.transform = `translate(calc(-50% + ${dx}px), calc(-50% + ${dy}px))`;
    };
    joyEl.addEventListener('pointerdown', (e) => {
      joy.active = true;
      moveTarget = null;
      joyEl.setPointerCapture(e.pointerId);
      setJoy(e.clientX, e.clientY);
    });
    joyEl.addEventListener('pointermove', (e) => { if (joy.active) setJoy(e.clientX, e.clientY); });
    const resetJoy = () => {
      joy.active = false; joy.dx = 0; joy.dy = 0;
      knobEl.style.transform = 'translate(-50%, -50%)';
    };
    joyEl.addEventListener('pointerup', resetJoy);
    joyEl.addEventListener('pointercancel', resetJoy);
  }

  function loop(ts) {
    rafId = requestAnimationFrame(loop);
    if (!vrOpen || !renderer || !scene || !camera) return;

    const dt = Math.min(0.05, (ts - lastTime) * 0.001 || 0.016);
    lastTime = ts;
    const t = ts * 0.001;

    // Smooth door hinge animation
    const targetDoor = doorOpen ? 1 : 0;
    doorProgress += (targetDoor - doorProgress) * Math.min(1, dt * 4.5);
    if (leftDoor && rightDoor) {
      leftDoor.rotation.y = -doorProgress * (Math.PI * 0.56);
      rightDoor.rotation.y = doorProgress * (Math.PI * 0.56);
    }

    if (!paused && !panelOpen) {
      if (moveTarget) {
        camPos.x += (moveTarget.x - camPos.x) * Math.min(1, dt * 4.5);
        camPos.z += (moveTarget.z - camPos.z) * Math.min(1, dt * 4.5);
        camYaw += (moveTarget.yaw - camYaw) * Math.min(1, dt * 4.5);
        camPitch += (moveTarget.pitch - camPitch) * Math.min(1, dt * 4.5);
        if (Math.hypot(moveTarget.x - camPos.x, moveTarget.z - camPos.z) < 0.08) moveTarget = null;
      } else {
        let fwd = -joy.dy;
        let strafe = joy.dx;
        if (keys.KeyW || keys.ArrowUp) fwd += 1;
        if (keys.KeyS || keys.ArrowDown) fwd -= 1;
        if (keys.KeyD) strafe += 1;
        if (keys.KeyA) strafe -= 1;
        if (keys.ArrowLeft) camYaw += 1.65 * dt;
        if (keys.ArrowRight) camYaw -= 1.65 * dt;

        const speed = 3.8 * dt;
        if (fwd !== 0 || strafe !== 0) {
          const sinY = Math.sin(camYaw);
          const cosY = Math.cos(camYaw);
          const nx = camPos.x + (-sinY * fwd + cosY * strafe) * speed;
          const nz = camPos.z + (-cosY * fwd - sinY * strafe) * speed;
          if (!collides(nx, camPos.z)) camPos.x = nx;
          if (!collides(camPos.x, nz)) camPos.z = nz;
        }
      }
    }

    // Proximity prompts (door & desks)
    const distDoor = Math.hypot(camPos.x, camPos.z - 8);
    vrDoorBtn.hidden = distDoor >= 5.0;
    vrDoorBtn.textContent = doorOpen ? 'إغلاق البوابة (Space)' : 'فتح البوابة (Space)';

    if (camPos.z > 8.2) {
      vrRoomLabel.textContent = 'المدخل الخارجي';
      vrContext.hidden = true;
      nearStationId = null;
    } else {
      let bestId = null;
      let bestDist = 4.6;
      for (const st of Object.values(STATIONS)) {
        const d = Math.hypot(camPos.x - st.pos.x, camPos.z - st.pos.z);
        if (d < bestDist) { bestDist = d; bestId = st.id; }
      }
      nearStationId = bestId;
      if (bestId) {
        activeStationId = bestId;
        vrRoomLabel.textContent = STATIONS[bestId].label;
        vrContextText.textContent = STATIONS[bestId].label;
        vrContextAction.textContent = STATIONS[bestId].actionText;
        vrContext.hidden = false;
      } else {
        vrRoomLabel.textContent = 'القاعة الرئيسية';
        vrContext.hidden = true;
      }
    }

    paperMarkers.forEach((m) => {
      const act = m.stationId === nearStationId;
      m.ring.position.y = 1.24 + Math.sin(t * 2.4 + m.phase) * 0.04;
      const sc = act ? 1.15 + Math.sin(t * 4) * 0.07 : 0.95;
      m.ring.scale.set(sc, sc, 1);
      m.ring.material.opacity = act ? 0.95 : 0.5;
    });

    camera.position.set(camPos.x, camPos.y, camPos.z);
    camera.rotation.order = 'YXZ';
    camera.rotation.y = camYaw;
    camera.rotation.x = camPitch;
    renderer.render(scene, camera);
  }

  function enterVR(stationId = null) {
    vrShell.classList.add('open');
    vrShell.setAttribute('aria-hidden', 'false');
    vrOpen = true;
    paused = false;
    panelOpen = false;
    vrPause.hidden = true;
    vrDeskPanel.hidden = true;
    vrFloorplanPanel.hidden = true;
    document.body.style.overflow = 'hidden';

    const finishOpen = () => {
      if (!initialized && !buildScene()) return;
      vrFallback.hidden = true;
      if (stationId && STATIONS[stationId]) {
        doorOpen = true;
        doorProgress = 1;
        camPos = { ...STATIONS[stationId].cam };
        camYaw = STATIONS[stationId].cam.yaw;
        camPitch = STATIONS[stationId].cam.pitch;
        activeStationId = stationId;
        vrRoomLabel.textContent = STATIONS[stationId].label;
      } else {
        doorOpen = false;
        doorProgress = 0;
        camPos = { x: 0, y: 1.72, z: 12.8 };
        camYaw = 0;
        camPitch = 0;
      }
      if (renderer && camera && vrMount) {
        const w = vrMount.clientWidth || window.innerWidth;
        const h = vrMount.clientHeight || window.innerHeight;
        renderer.setSize(w, h, false);
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
      }
      lastTime = performance.now();
      if (!rafId) loop(lastTime);
    };

    if (typeof window.THREE === 'undefined') {
      vrRoomLabel.textContent = 'جارٍ تحميل المقر 3D...';
      loadThreeFromFallbacks().then(finishOpen);
      return;
    }
    finishOpen();
  }

  function exitVR() {
    vrOpen = false;
    vrShell.classList.remove('open');
    vrShell.setAttribute('aria-hidden', 'true');
    document.body.style.overflow = '';
    if (document.pointerLockElement) document.exitPointerLock();
  }

  document.getElementById('enterNowBtn').addEventListener('click', () => enterVR());
  const enterFromNavBtn = document.getElementById('enterFromNavBtn');
  if (enterFromNavBtn) enterFromNavBtn.addEventListener('click', () => {
    if (mainNav) { mainNav.classList.remove('open'); }
    if (menuToggle) { menuToggle.setAttribute('aria-expanded', 'false'); }
    enterVR();
  });
  document.getElementById('enterFromContactBtn').addEventListener('click', () => enterVR());
  document.querySelectorAll('[data-enter-station]').forEach((b) => {
    b.addEventListener('click', () => enterVR(b.dataset.enterStation));
  });
  document.getElementById('vrExitBtn').addEventListener('click', exitVR);
  document.getElementById('vrFallbackExitBtn').addEventListener('click', exitVR);
  document.getElementById('vrPauseExitBtn').addEventListener('click', exitVR);
  document.getElementById('vrResumeBtn').addEventListener('click', () => {
    paused = false;
    vrPause.hidden = true;
  });
  document.getElementById('vrHomeBtn').addEventListener('click', () => {
    doorOpen = false;
    moveTarget = null;
    camPos = { x: 0, y: 1.72, z: 12.8 };
    camYaw = 0;
    camPitch = 0;
  });
  vrDoorBtn.addEventListener('click', toggleDoor);
  document.getElementById('vrPointerLockBtn').addEventListener('click', () => {
    if (renderer && renderer.domElement.requestPointerLock) {
      renderer.domElement.requestPointerLock();
    }
  });
  document.getElementById('vrFloorplanBtn').addEventListener('click', () => {
    vrFloorplanPanel.hidden = false;
    panelOpen = true;
  });
  document.getElementById('vrFloorplanClose').addEventListener('click', () => {
    vrFloorplanPanel.hidden = true;
    panelOpen = false;
  });
  vrContextAction.addEventListener('click', () => openDeskPanel(nearStationId || activeStationId));
  document.getElementById('vrDeskClose').addEventListener('click', () => {
    vrDeskPanel.hidden = true;
    panelOpen = false;
  });
  document.getElementById('vrDeskContinueBtn').addEventListener('click', () => {
    vrDeskPanel.hidden = true;
    panelOpen = false;
  });
  document.getElementById('vrDeskFormBtn').addEventListener('click', () => {
    const st = STATIONS[activeStationId];
    vrDeskPanel.hidden = true;
    panelOpen = false;
    exitVR();
    openConventionalForm(st ? st.formType : 'طلب مساعدة — بهو الاستقبال');
  });

  /* ===== 3b. البحث والتصفية السريعة للخدمات (ستايل YemenHR) ===== */
  const catPills = document.querySelectorAll('.cat-pill');
  const serviceSearch = document.getElementById('serviceSearch');
  const serviceRows = document.querySelectorAll('.service-row');
  const serviceCards = document.querySelectorAll('.service-m-card');
  const servicesCountEl = document.getElementById('servicesCount');
  const emptySearchMsg = document.getElementById('emptySearchMsg');
  let activeCat = 'all';

  function applyServiceFilters() {
    const q = (serviceSearch ? serviceSearch.value : '').trim().toLowerCase();
    let visibleCount = 0;
    const matchItem = (el) => {
      const cat = el.dataset.cat || '';
      const hay = ((el.dataset.search || '') + ' ' + el.textContent).toLowerCase();
      return (activeCat === 'all' || cat === activeCat) && (!q || hay.includes(q));
    };
    serviceRows.forEach((row) => {
      const ok = matchItem(row);
      row.hidden = !ok;
      if (ok) visibleCount++;
    });
    serviceCards.forEach((card) => {
      card.hidden = !matchItem(card);
    });
    if (servicesCountEl) servicesCountEl.textContent = String(visibleCount);
    if (emptySearchMsg) emptySearchMsg.hidden = visibleCount > 0;
  }

  catPills.forEach((pill) => {
    pill.addEventListener('click', () => {
      catPills.forEach((p) => p.classList.remove('active'));
      pill.classList.add('active');
      activeCat = pill.dataset.cat || 'all';
      applyServiceFilters();
    });
  });
  if (serviceSearch) {
    serviceSearch.addEventListener('input', applyServiceFilters);
  }

})();
