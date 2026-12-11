(function () {
  document.addEventListener('DOMContentLoaded', () => {
    const root = document.getElementById('jusoor-portal-v2');
    if (!root) return;

    root.innerHTML = `
      <div class="card p-5 space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 class="text-base font-extrabold text-slate-900">بوابة تسجيل ومتابعة النازحين (نموذج المرحلة 1)</h2>
            <p class="text-xs text-slate-500">معالج تسجيل عربي للهاتف، متابعة برقم الطلب، ولوحة مراجعة بشرية للموظفين.</p>
          </div>
          <span class="px-3 py-1 rounded-full text-xs font-bold bg-amber-50 text-amber-800 border border-amber-200">بيانات اصطناعية للتجربة فقط</span>
        </div>
        <div class="flex flex-wrap gap-2 text-xs">
          <button type="button" data-portal-tab="register" class="portal-tab-btn px-3 py-2 rounded-xl font-bold bg-emerald-600 text-white">1. تقديم طلب تسجيل</button>
          <button type="button" data-portal-tab="track" class="portal-tab-btn px-3 py-2 rounded-xl font-bold bg-slate-100 text-slate-700">2. متابعة الطلب والتواصل</button>
          <button type="button" data-portal-tab="staff" class="portal-tab-btn px-3 py-2 rounded-xl font-bold bg-slate-100 text-slate-700">3. مراجعة الموظفين</button>
        </div>
        <div id="portalTab-register" class="space-y-3 text-xs">
          <div class="flex items-center justify-between bg-slate-50 border border-slate-200 rounded-xl p-2.5">
            <span id="portalStepLabel" class="font-bold text-slate-800">الخطوة 1 من 4: بيانات مقدم الطلب والموقع</span>
            <span id="portalStepProgress" class="text-emerald-700 font-extrabold">25%</span>
          </div>
          <div id="portalStep1" class="grid grid-cols-1 md:grid-cols-2 gap-2.5">
            <input id="p2HeadName" type="text" placeholder="الاسم الكامل لرب الأسرة (مثال تجريبي)" class="p-2.5 rounded-xl border border-slate-200 bg-white">
            <input id="p2Phone" type="tel" placeholder="رقم التواصل / واتساب (مثال: 770000000)" class="p-2.5 rounded-xl border border-slate-200 bg-white">
            <input id="p2Gov" type="text" placeholder="المحافظة (مثال: مأرب / تعز / حضرموت)" class="p-2.5 rounded-xl border border-slate-200 bg-white">
            <input id="p2Camp" type="text" placeholder="المديرية / المخيم أو التجمع" class="p-2.5 rounded-xl border border-slate-200 bg-white">
          </div>
          <div id="portalStep2" class="hidden space-y-2.5">
            <div class="flex items-center justify-between">
              <span class="font-bold text-slate-700">أفراد الأسرة المرافقون:</span>
              <button type="button" id="p2AddMemberBtn" class="px-3 py-1.5 rounded-lg bg-emerald-50 text-emerald-700 border border-emerald-200 font-bold">+ إضافة فرد</button>
            </div>
            <div id="p2MembersList" class="space-y-2"></div>
          </div>
          <div id="portalStep3" class="hidden space-y-2.5">
            <div class="font-bold text-slate-700">اختر الاحتياجات الأساسية العاجلة:</div>
            <div class="grid grid-cols-2 md:grid-cols-5 gap-2">
              <label class="p-2 rounded-xl border border-slate-200 bg-slate-50 flex items-center gap-1.5"><input type="checkbox" class="p2-need" value="غذاء"><span>غذاء</span></label>
              <label class="p2-need-wrap p-2 rounded-xl border border-slate-200 bg-slate-50 flex items-center gap-1.5"><input type="checkbox" class="p2-need" value="مياه"><span>مياه</span></label>
              <label class="p2-need-wrap p-2 rounded-xl border border-slate-200 bg-slate-50 flex items-center gap-1.5"><input type="checkbox" class="p2-need" value="مأوى"><span>مأوى</span></label>
              <label class="p2-need-wrap p-2 rounded-xl border border-slate-200 bg-slate-50 flex items-center gap-1.5"><input type="checkbox" class="p2-need" value="رعاية صحية"><span>رعاية صحية</span></label>
              <label class="p2-need-wrap p-2 rounded-xl border border-slate-200 bg-slate-50 flex items-center gap-1.5"><input type="checkbox" class="p2-need" value="حماية وتعليم"><span>حماية وتعليم</span></label>
            </div>
            <textarea id="p2Notes" rows="2" placeholder="تفاصيل إضافية عن الحالة (اختياري)" class="w-full p-2.5 rounded-xl border border-slate-200 bg-white"></textarea>
          </div>
          <div id="portalStep4" class="hidden space-y-2.5">
            <div id="p2ReviewSummary" class="p-3 rounded-xl border border-slate-200 bg-slate-50 space-y-1 text-slate-700"></div>
            <label class="flex items-center gap-2 text-slate-700"><input id="p2Consent" type="checkbox"><span>أوافق على تسجيل هذه البيانات التجريبية للمراجعة البشرية (وضع تجريبي فقط).</span></label>
          </div>
          <div class="flex items-center justify-between gap-2 pt-1">
            <button type="button" id="p2PrevBtn" class="hidden px-4 py-2 rounded-xl bg-slate-100 text-slate-700 font-bold">السابق</button>
            <button type="button" id="p2NextBtn" class="px-4 py-2 rounded-xl bg-emerald-600 text-white font-bold">التالي</button>
            <button type="button" id="p2SubmitBtn" class="hidden px-4 py-2 rounded-xl bg-emerald-700 text-white font-bold">إرسال الطلب التجريبي</button>
          </div>
          <div id="p2SubmitResult" class="hidden p-3 rounded-xl border border-emerald-200 bg-emerald-50 text-emerald-900 space-y-1"></div>
        </div>
        <div id="portalTab-track" class="hidden space-y-3 text-xs">
          <div class="grid grid-cols-1 md:grid-cols-3 gap-2">
            <input id="p2TrackCode" type="text" placeholder="رقم المتابعة (مثال: JSR-104288)" class="p-2.5 rounded-xl border border-slate-200 bg-white">
            <input id="p2TrackPin" type="text" placeholder="رمز التحقق PIN (مثال: 4821)" class="p-2.5 rounded-xl border border-slate-200 bg-white">
            <div class="flex gap-2">
              <button type="button" id="p2TrackBtn" class="flex-1 px-3 py-2 rounded-xl bg-emerald-600 text-white font-bold">عرض الحالة</button>
              <button type="button" id="p2FillDemoBtn" class="px-3 py-2 rounded-xl bg-slate-100 text-slate-700 font-bold">مثال تجريبي</button>
            </div>
          </div>
          <div id="p2TrackOutput" class="space-y-2"></div>
        </div>
        <div id="portalTab-staff" class="hidden space-y-3 text-xs">
          <div class="p-2.5 rounded-xl border border-indigo-200 bg-indigo-50 text-indigo-900">
            لوحة مراجعة الموظفين (نموذج تجريبي محلي): كل طلب جديد يدخل بحالة <b>بانتظار المراجعة</b> ولا يُعتمد إلا بقرار بشري.
          </div>
          <div id="p2StaffList" class="space-y-2.5"></div>
        </div>
      </div>`;

    const STORAGE_KEY = 'jusoor_portal_demo_v1';
    const STATUS_AR = {
      submitted: 'تم الاستلام (بانتظار المراجعة)',
      under_review: 'قيد المراجعة البشرية',
      needs_info: 'مطلوب استكمال معلومات',
      approved: 'معتمد بعد التحقق البشري',
      rejected: 'مرفوض'
    };

    function saveRecords(list) {
      try { localStorage.setItem(STORAGE_KEY, JSON.stringify(list)); } catch (_) {}
    }

    function loadRecords() {
      try {
        const raw = localStorage.getItem(STORAGE_KEY);
        if (raw) {
          const parsed = JSON.parse(raw);
          if (Array.isArray(parsed) && parsed.length) return parsed;
        }
      } catch (_) {}
      const seed = [
        {
          tracking_code: 'JSR-104288',
          pin: '4821',
          head_name: 'أحمد صالح (تجريبي)',
          phone: '770000111',
          governorate: 'مأرب',
          camp: 'مخيم الجفينة',
          members: [{ relation: 'زوجة', age_group: 'بالغ', special_need: 'لا' }, { relation: 'طفل', age_group: 'أقل من 5 سنوات', special_need: 'لا' }],
          needs: ['غذاء', 'مأوى'],
          notes: 'بيانات اصطناعية لاختبار المتابعة',
          status: 'needs_info',
          messages: [{ sender: 'staff', text: 'يرجى تأكيد رقم المربع داخل المخيم لاستكمال المراجعة.', at: '2026-12-11' }]
        },
        {
          tracking_code: 'JSR-209514',
          pin: '7310',
          head_name: 'فاطمة علي (تجريبي)',
          phone: '770000222',
          governorate: 'تعز',
          camp: 'تجمع المدينة',
          members: [{ relation: 'طفل', age_group: '6-17 سنة', special_need: 'حالة صحية' }],
          needs: ['رعاية صحية', 'مياه'],
          notes: 'بيانات اصطناعية للمراجعة البشرية',
          status: 'submitted',
          messages: []
        }
      ];
      saveRecords(seed);
      return seed;
    }

    let currentStep = 1;
    const membersBox = document.getElementById('p2MembersList');
    function addMemberRow() {
      if (!membersBox) return;
      const row = document.createElement('div');
      row.className = 'grid grid-cols-3 gap-2 items-center p-2 rounded-xl border border-slate-200 bg-slate-50 p2-member-row';
      row.innerHTML = '<input type="text" placeholder="الصلة (زوجة/طفل)" class="p2-m-rel p-1.5 rounded-lg border border-slate-200 bg-white">' +
        '<select class="p2-m-age p-1.5 rounded-lg border border-slate-200 bg-white"><option value="أقل من 5 سنوات">أقل من 5</option><option value="6-17 سنة">6-17 سنة</option><option value="بالغ">بالغ</option><option value="كبير سن">كبير سن</option></select>' +
        '<select class="p2-m-spec p-1.5 rounded-lg border border-slate-200 bg-white"><option value="لا">لا توجد حالة خاصة</option><option value="نعم">حالة مرضية/إعاقة</option></select>';
      membersBox.appendChild(row);
    }
    addMemberRow();
    document.getElementById('p2AddMemberBtn')?.addEventListener('click', addMemberRow);

    const collectMembers = () => Array.from(document.querySelectorAll('.p2-member-row')).map(r => ({
      relation: (r.querySelector('.p2-m-rel')?.value || '').trim() || 'فرد أسرة',
      age_group: r.querySelector('.p2-m-age')?.value || 'بالغ',
      special_need: r.querySelector('.p2-m-spec')?.value || 'لا'
    }));
    const collectNeeds = () => Array.from(document.querySelectorAll('.p2-need:checked')).map(c => c.value);

    function updateStepUI() {
      const titles = {
        1: 'الخطوة 1 من 4: بيانات مقدم الطلب والموقع',
        2: 'الخطوة 2 من 4: أفراد الأسرة',
        3: 'الخطوة 3 من 4: الاحتياجات الأساسية',
        4: 'الخطوة 4 من 4: المراجعة والموافقة'
      };
      for (let i = 1; i <= 4; i++) document.getElementById('portalStep' + i)?.classList.toggle('hidden', i !== currentStep);
      const lbl = document.getElementById('portalStepLabel');
      const prog = document.getElementById('portalStepProgress');
      if (lbl) lbl.textContent = titles[currentStep];
      if (prog) prog.textContent = String(currentStep * 25) + '%';
      document.getElementById('p2PrevBtn')?.classList.toggle('hidden', currentStep === 1);
      document.getElementById('p2NextBtn')?.classList.toggle('hidden', currentStep === 4);
      document.getElementById('p2SubmitBtn')?.classList.toggle('hidden', currentStep !== 4);
      if (currentStep === 4) {
        const sum = document.getElementById('p2ReviewSummary');
        const name = (document.getElementById('p2HeadName')?.value || '').trim() || 'غير محدد';
        const gov = (document.getElementById('p2Gov')?.value || '').trim() || 'غير محدد';
        const camp = (document.getElementById('p2Camp')?.value || '').trim() || 'غير محدد';
        if (sum) sum.textContent = 'مقدم الطلب: ' + name + ' | الموقع: ' + gov + ' - ' + camp + ' | أفراد: ' + collectMembers().length + ' | الاحتياجات: ' + (collectNeeds().join('، ') || 'غير محددة');
      }
    }

    document.getElementById('p2PrevBtn')?.addEventListener('click', () => { if (currentStep > 1) { currentStep--; updateStepUI(); } });
    document.getElementById('p2NextBtn')?.addEventListener('click', () => { if (currentStep < 4) { currentStep++; updateStepUI(); } });
    document.getElementById('p2SubmitBtn')?.addEventListener('click', () => {
      const resBox = document.getElementById('p2SubmitResult');
      if (!document.getElementById('p2Consent')?.checked) {
        if (resBox) { resBox.classList.remove('hidden'); resBox.textContent = 'يرجى تحديد مربع الموافقة قبل إرسال الطلب التجريبي.'; }
        return;
      }
      const code = 'JSR-' + String(Math.floor(100000 + Math.random() * 900000));
      const pin = String(Math.floor(1000 + Math.random() * 9000));
      const rec = {
        tracking_code: code, pin,
        head_name: (document.getElementById('p2HeadName')?.value || '').trim() || 'مقدم طلب تجريبي',
        phone: (document.getElementById('p2Phone')?.value || '').trim() || '770000000',
        governorate: (document.getElementById('p2Gov')?.value || '').trim() || 'غير محدد',
        camp: (document.getElementById('p2Camp')?.value || '').trim() || 'غير محدد',
        members: collectMembers(), needs: collectNeeds(),
        notes: (document.getElementById('p2Notes')?.value || '').trim(),
        status: 'submitted', messages: []
      };
      const list = loadRecords();
      list.unshift(rec);
      saveRecords(list);
      if (resBox) {
        resBox.classList.remove('hidden');
        resBox.textContent = 'تم حفظ الطلب التجريبي بنجاح. رقم المتابعة: ' + code + ' | رمز التحقق PIN: ' + pin + ' | الحالة: ' + STATUS_AR[rec.status];
      }
    });

    function renderTrack(code, pin) {
      const out = document.getElementById('p2TrackOutput');
      if (!out) return;
      const list = loadRecords();
      const found = list.find(x => x.tracking_code === code && x.pin === pin);
      out.replaceChildren();
      if (!found) {
        const err = document.createElement('div');
        err.className = 'p-3 rounded-xl border border-rose-200 bg-rose-50 text-rose-800';
        err.textContent = 'لم يتم العثور على طلب مطابق لرقم المتابعة ورمز التحقق.';
        out.appendChild(err);
        return;
      }
      const card = document.createElement('div');
      card.className = 'p-3 rounded-xl border border-slate-200 bg-slate-50 space-y-2';
      const head = document.createElement('div');
      head.className = 'font-extrabold text-slate-900';
      head.textContent = found.tracking_code + ' — ' + (STATUS_AR[found.status] || found.status);
      const meta = document.createElement('div');
      meta.className = 'text-slate-600';
      meta.textContent = 'الموقع: ' + found.governorate + ' - ' + found.camp + ' | الاحتياجات: ' + (found.needs.join('، ') || 'غير محددة');
      const msgBox = document.createElement('div');
      msgBox.className = 'space-y-1';
      (found.messages || []).forEach(m => {
        const line = document.createElement('div');
        line.className = 'p-2 rounded-lg bg-white border border-slate-200';
        line.textContent = (m.sender === 'staff' ? 'فريق المراجعة: ' : 'مقدم الطلب: ') + m.text;
        msgBox.appendChild(line);
      });
      const replyRow = document.createElement('div');
      replyRow.className = 'flex gap-2 pt-1';
      const inp = document.createElement('input');
      inp.type = 'text'; inp.placeholder = 'أرسل رداً لفريق المراجعة...';
      inp.className = 'flex-1 p-2 rounded-lg border border-slate-200 bg-white';
      const btn = document.createElement('button');
      btn.type = 'button'; btn.textContent = 'إرسال';
      btn.className = 'px-3 py-1.5 rounded-lg bg-emerald-600 text-white font-bold';
      btn.addEventListener('click', () => {
        const txt = inp.value.trim();
        if (!txt) return;
        found.messages.push({ sender: 'applicant', text: txt, at: new Date().toISOString().slice(0, 10) });
        saveRecords(list);
        renderTrack(code, pin);
      });
      replyRow.append(inp, btn);
      card.append(head, meta, msgBox, replyRow);
      out.appendChild(card);
    }

    document.getElementById('p2FillDemoBtn')?.addEventListener('click', () => {
      const c = document.getElementById('p2TrackCode'); const p = document.getElementById('p2TrackPin');
      if (c) c.value = 'JSR-104288'; if (p) p.value = '4821';
      renderTrack('JSR-104288', '4821');
    });
    document.getElementById('p2TrackBtn')?.addEventListener('click', () => {
      renderTrack((document.getElementById('p2TrackCode')?.value || '').trim().toUpperCase(), (document.getElementById('p2TrackPin')?.value || '').trim());
    });

    function renderStaffList() {
      const box = document.getElementById('p2StaffList');
      if (!box) return;
      const list = loadRecords();
      box.replaceChildren();
      list.forEach(item => {
        const card = document.createElement('div');
        card.className = 'p-3 rounded-xl border border-slate-200 bg-white space-y-2';
        const title = document.createElement('div');
        title.className = 'font-extrabold text-slate-900';
        title.textContent = item.tracking_code + ' | ' + item.head_name + ' (' + (STATUS_AR[item.status] || item.status) + ')';
        const info = document.createElement('div');
        info.className = 'text-slate-600';
        info.textContent = item.governorate + ' - ' + item.camp + ' | أفراد: ' + (item.members?.length || 0) + ' | احتياجات: ' + (item.needs?.join('، ') || '—');
        const actions = document.createElement('div');
        actions.className = 'flex flex-wrap gap-1.5';
        [['under_review', 'قيد المراجعة'], ['needs_info', 'طلب معلومات'], ['approved', 'اعتماد بشري'], ['rejected', 'رفض']].forEach(([st, label]) => {
          const b = document.createElement('button');
          b.type = 'button';
          b.className = 'px-2.5 py-1 rounded-lg border border-slate-200 bg-slate-50 font-bold text-slate-700 hover:bg-emerald-50';
          b.textContent = label;
          b.addEventListener('click', () => {
            item.status = st;
            if (st === 'needs_info') item.messages.push({ sender: 'staff', text: 'يرجى تحديث تفاصيل الاحتياج أو الموقع للمتابعة.', at: new Date().toISOString().slice(0, 10) });
            saveRecords(list);
            renderStaffList();
          });
          actions.appendChild(b);
        });
        card.append(title, info, actions);
        box.appendChild(card);
      });
    }

    document.querySelectorAll('.portal-tab-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const target = btn.getAttribute('data-portal-tab');
        document.querySelectorAll('.portal-tab-btn').forEach(b => {
          b.className = b === btn
            ? 'portal-tab-btn px-3 py-2 rounded-xl font-bold bg-emerald-600 text-white'
            : 'portal-tab-btn px-3 py-2 rounded-xl font-bold bg-slate-100 text-slate-700';
        });
        ['register', 'track', 'staff'].forEach(t => document.getElementById('portalTab-' + t)?.classList.toggle('hidden', t !== target));
        if (target === 'staff') renderStaffList();
      });
    });
  });
})();
