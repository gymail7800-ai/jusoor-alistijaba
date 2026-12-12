(function () {
  document.addEventListener('DOMContentLoaded', () => {
    const root = document.getElementById('jusoor-portal-v2');
    if (!root) return;

    const SUPABASE_URL = 'https://' + 'qqblgfwujlvvngknaqow' + '.supabase.co';
    const SUPABASE_KEY = 'sb_publishable_DX-RX0_67fsD6Il4KBC_w_oZ2hHjuM';
    const sb = (typeof window !== 'undefined' && window.supabase?.createClient)
      ? window.supabase.createClient(SUPABASE_URL, SUPABASE_KEY)
      : null;

    root.innerHTML = `
      <div class="card p-5 space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 class="text-base font-extrabold text-slate-900">بوابة تسجيل ومتابعة النازحين (نموذج المرحلة 1)</h2>
            <p class="text-xs text-slate-500">معالج تسجيل عربي للهاتف، متابعة برقم الطلب، ولوحة مراجعة بشرية للموظفين.</p>
          </div>
          <div class="flex flex-wrap items-center gap-2">
            <span class="px-3 py-1 rounded-full text-xs font-bold bg-amber-50 text-amber-800 border border-amber-200">بيانات اصطناعية للتجربة فقط</span>
            <span class="px-3 py-1 rounded-full text-xs font-bold bg-rose-50 text-rose-800 border border-rose-200">التسجيل الحقيقي مغلق حتى اعتماد الإنتاج</span>
          </div>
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
            لوحة مراجعة الموظفين (نموذج تجريبي + ربط مباشر عند تسجيل الدخول): كل طلب جديد يدخل بحالة <b>بانتظار المراجعة</b> ولا يُعتمد إلا بقرار بشري.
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

    document.getElementById('p2SubmitBtn')?.addEventListener('click', async () => {
      const submitBtn = document.getElementById('p2SubmitBtn');
      const resBox = document.getElementById('p2SubmitResult');
      const consent = Boolean(document.getElementById('p2Consent')?.checked);
      if (!consent) {
        if (resBox) { resBox.classList.remove('hidden'); resBox.textContent = 'يرجى تحديد مربع الموافقة قبل إرسال الطلب التجريبي.'; }
        return;
      }

      const headName = (document.getElementById('p2HeadName')?.value || '').trim();
      const phone = (document.getElementById('p2Phone')?.value || '').trim();
      if (!headName || !phone) {
        if (resBox) {
          resBox.classList.remove('hidden');
          resBox.textContent = 'يرجى إدخال الاسم الكامل لرب الأسرة ورقم التواصل بشكل صريح قبل إرسال الطلب.';
        }
        return;
      }

      const governorate = (document.getElementById('p2Gov')?.value || '').trim() || 'غير محدد';
      const camp = (document.getElementById('p2Camp')?.value || '').trim() || 'غير محدد';
      const notes = (document.getElementById('p2Notes')?.value || '').trim();
      const rawMembers = collectMembers();
      const rawNeeds = collectNeeds();

      const rpcMembers = rawMembers.map(m => ({
        relation: m.relation,
        age_group: m.age_group,
        special_need: m.special_need === true || m.special_need === 'نعم'
      }));
      const rpcNeeds = rawNeeds.map(category => ({
        category,
        urgency: 'high',
        details: ''
      }));

      if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.textContent = 'جاري الإرسال...';
      }

      try {
        if (sb) {
          try {
            const { data, error } = await sb.rpc('submit_displaced_request', {
              p_head_name: headName,
              p_phone: phone,
              p_governorate: governorate,
              p_district: camp,
              p_camp: camp,
              p_housing_type: 'camp',
              p_priority_level: 'normal',
              p_notes: notes,
              p_consent: consent,
              p_members: rpcMembers,
              p_needs: rpcNeeds
            });
            const row = Array.isArray(data) ? data[0] : data;
            if (!error && row && row.tracking_code && row.pin) {
              if (resBox) {
                resBox.classList.remove('hidden');
                resBox.textContent = 'تم إرسال الطلب بنجاح. رقم المتابعة: ' + row.tracking_code + ' | رمز التحقق PIN: ' + row.pin + ' | الحالة: ' + (STATUS_AR[row.status || 'submitted'] || row.status);
              }
              return;
            }
          } catch (_) {}
        }

        const randArr = new Uint32Array(2);
        window.crypto.getRandomValues(randArr);
        const code = 'JSR-' + String(100000 + (randArr[0] % 900000));
        const pin = String(1000 + (randArr[1] % 9000));
        const rec = {
          tracking_code: code, pin,
          head_name: headName,
          phone,
          governorate,
          camp,
          members: rawMembers,
          needs: rawNeeds,
          notes,
          status: 'submitted',
          messages: []
        };
        const list = loadRecords();
        list.unshift(rec);
        saveRecords(list);
        if (resBox) {
          resBox.classList.remove('hidden');
          resBox.textContent = 'تم حفظ الطلب التجريبي محلياً بنجاح. رقم المتابعة: ' + code + ' | رمز التحقق PIN: ' + pin + ' | الحالة: ' + STATUS_AR[rec.status];
        }
      } finally {
        if (submitBtn) {
          submitBtn.disabled = false;
          submitBtn.textContent = 'إرسال الطلب التجريبي';
        }
      }
    });

    async function renderTrack(code, pin) {
      const out = document.getElementById('p2TrackOutput');
      if (!out) return;
      out.replaceChildren();

      if (!code || !pin) {
        const err = document.createElement('div');
        err.className = 'p-3 rounded-xl border border-rose-200 bg-rose-50 text-rose-800';
        err.textContent = 'يرجى إدخال رقم المتابعة ورمز التحقق.';
        out.appendChild(err);
        return;
      }

      let found = null;
      let isLive = false;

      if (sb) {
        try {
          const { data, error } = await sb.rpc('track_displaced_request', {
            p_tracking_code: code,
            p_pin: pin
          });
          const row = Array.isArray(data) ? data[0] : data;
          if (!error && row && (row.tracking_code || row.status)) {
            isLive = true;
            found = {
              tracking_code: row.tracking_code || code,
              pin,
              status: row.status || 'submitted',
              governorate: row.governorate || 'غير محدد',
              camp: row.camp || row.district || 'غير محدد',
              needs: Array.isArray(row.needs)
                ? row.needs.map(n => (typeof n === 'string' ? n : n?.category)).filter(Boolean)
                : [],
              messages: Array.isArray(row.messages) ? row.messages : []
            };
          }
        } catch (_) {}
      }

      if (!found) {
        const list = loadRecords();
        found = list.find(x => x.tracking_code === code && x.pin === pin) || null;
      }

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
      meta.textContent = 'الموقع: ' + found.governorate + ' - ' + found.camp + ' | الاحتياجات: ' + ((found.needs || []).join('، ') || 'غير محددة');
      const msgBox = document.createElement('div');
      msgBox.className = 'space-y-1';
      (found.messages || []).forEach(m => {
        const line = document.createElement('div');
        line.className = 'p-2 rounded-lg bg-white border border-slate-200';
        const isStaff = m.sender === 'staff' || m.sender_role === 'staff';
        line.textContent = (isStaff ? 'فريق المراجعة: ' : 'مقدم الطلب: ') + (m.text || m.message || m.body || '');
        msgBox.appendChild(line);
      });
      const replyRow = document.createElement('div');
      replyRow.className = 'flex gap-2 pt-1';
      const inp = document.createElement('input');
      inp.type = 'text';
      inp.placeholder = 'أرسل رداً لفريق المراجعة...';
      inp.className = 'flex-1 p-2 rounded-lg border border-slate-200 bg-white';
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.textContent = 'إرسال';
      btn.className = 'px-3 py-1.5 rounded-lg bg-emerald-600 text-white font-bold';
      btn.addEventListener('click', async () => {
        const txt = inp.value.trim();
        if (!txt) return;
        btn.disabled = true;
        try {
          if (isLive && sb) {
            const { error } = await sb.rpc('reply_displaced_request', {
              p_tracking_code: code,
              p_pin: pin,
              p_message: txt
            });
            if (!error) {
              await renderTrack(code, pin);
              return;
            }
          }
          const list = loadRecords();
          const localItem = list.find(x => x.tracking_code === code && x.pin === pin);
          if (localItem) {
            localItem.messages = localItem.messages || [];
            localItem.messages.push({ sender: 'applicant', text: txt, at: new Date().toISOString().slice(0, 10) });
            saveRecords(list);
          }
          await renderTrack(code, pin);
        } finally {
          btn.disabled = false;
        }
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

    async function renderStaffList() {
      const box = document.getElementById('p2StaffList');
      if (!box) return;
      box.replaceChildren();

      if (!sb) {
        const notice = document.createElement('div');
        notice.className = 'p-3 rounded-xl border border-amber-200 bg-amber-50 text-amber-800';
        notice.textContent = 'يتطلب عرض طلبات المراجعة واتخاذ القرارات البشرية تسجيل دخول الموظف الموثّق.';
        box.appendChild(notice);
        return;
      }

      let user = null;
      let authError = null;
      try {
        const { data: userData, error } = await sb.auth.getUser();
        authError = error;
        user = userData?.user || null;
      } catch (err) {
        authError = err;
      }

      if (authError) {
        const errBox = document.createElement('div');
        errBox.className = 'p-3 rounded-xl border border-rose-200 bg-rose-50 text-rose-800';
        errBox.textContent = 'تعذر التحقق من جلسة الموظف: ' + (authError.message || 'خطأ غير متوقع') + '. يرجى تسجيل دخول الموظف الموثّق.';
        box.appendChild(errBox);
        return;
      }

      if (!user) {
        const notice = document.createElement('div');
        notice.className = 'p-3 rounded-xl border border-amber-200 bg-amber-50 text-amber-800';
        notice.textContent = 'لا توجد جلسة موظف مصرح له حالياً. يرجى تسجيل دخول الموظف الموثّق لعرض الطلبات واتخاذ قرارات المراجعة.';
        box.appendChild(notice);
        return;
      }

      let liveRows = null;
      let queryError = null;
      try {
        const { data, error } = await sb
          .from('registration_requests')
          .select('*, request_pii(*), family_members(*), request_needs(*)')
          .order('created_at', { ascending: false });
        if (error) {
          queryError = error;
        } else if (Array.isArray(data)) {
          liveRows = data;
        }
      } catch (err) {
        queryError = err;
      }

      if (queryError) {
        const errBox = document.createElement('div');
        errBox.className = 'p-3 rounded-xl border border-rose-200 bg-rose-50 text-rose-800';
        errBox.textContent = 'تعذر تحميل طلبات المراجعة من قاعدة البيانات: ' + (queryError.message || 'تحقق من صلاحيات الموظف.');
        box.appendChild(errBox);
        return;
      }

      if (!Array.isArray(liveRows) || !liveRows.length) {
        const empty = document.createElement('div');
        empty.className = 'p-3 rounded-xl border border-slate-200 bg-white text-slate-600';
        empty.textContent = 'لا توجد طلبات مسجلة في قاعدة البيانات حالياً.';
        box.appendChild(empty);
        return;
      }

      const staffErrorBox = document.createElement('div');
      staffErrorBox.className = 'hidden p-3 rounded-xl border border-rose-200 bg-rose-50 text-rose-800';
      box.appendChild(staffErrorBox);

      liveRows.forEach(item => {
        const pii = Array.isArray(item.request_pii) ? item.request_pii[0] : item.request_pii;
        const headName = pii?.head_name || item.head_name || 'غير محدد';
        const gov = item.governorate || 'غير محدد';
        const camp = item.camp || item.district || 'غير محدد';
        const needs = (item.request_needs || []).map(n => n?.category || n).filter(Boolean);
        const membersCount = item.family_members?.length || 0;

        const card = document.createElement('div');
        card.className = 'p-3 rounded-xl border border-slate-200 bg-white space-y-2';
        const title = document.createElement('div');
        title.className = 'font-extrabold text-slate-900';
        title.textContent = (item.tracking_code || item.id) + ' | ' + headName + ' (' + (STATUS_AR[item.status] || item.status) + ')';
        const info = document.createElement('div');
        info.className = 'text-slate-600';
        info.textContent = gov + ' - ' + camp + ' | أفراد: ' + membersCount + ' | احتياجات: ' + (needs.join('، ') || '—');
        const actions = document.createElement('div');
        actions.className = 'flex flex-wrap gap-1.5';
        [['under_review', 'قيد المراجعة'], ['needs_info', 'طلب معلومات'], ['approved', 'اعتماد بشري'], ['rejected', 'رفض']].forEach(([st, label]) => {
          const b = document.createElement('button');
          b.type = 'button';
          b.className = 'px-2.5 py-1 rounded-lg border border-slate-200 bg-slate-50 font-bold text-slate-700 hover:bg-emerald-50';
          b.textContent = label;
          b.addEventListener('click', async () => {
            b.disabled = true;
            staffErrorBox.classList.add('hidden');
            try {
              const noteText = st === 'needs_info' ? 'يرجى تحديث تفاصيل الاحتياج أو الموقع للمتابعة.' : '';
              const { error } = await sb.rpc('staff_review_displaced_request', {
                p_request_id: item.id,
                p_new_status: st,
                p_note: noteText
              });
              if (error) {
                staffErrorBox.textContent = 'تعذر تحديث حالة الطلب: ' + (error.message || 'خطأ في الصلاحيات أو الاتصال.');
                staffErrorBox.classList.remove('hidden');
                return;
              }
              await renderStaffList();
            } catch (err) {
              staffErrorBox.textContent = 'تعذر تحديث حالة الطلب: ' + (err?.message || 'خطأ غير متوقع.');
              staffErrorBox.classList.remove('hidden');
            } finally {
              b.disabled = false;
            }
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
