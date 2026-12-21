
    const SB_URL = 'https://' + 'qqblgfwujlvvngknaqow' + '.supabase' + '.co';
    const SB_KEY = 'sb_publishable_DX-RXO_67fsD6Ilc4KBC_w_oZ2hHjuM';
    let sb = null; try { if (window.supabase && typeof window.supabase.createClient === 'function') sb = window.supabase.createClient(SB_URL, SB_KEY); } catch (e) { console.warn('Supabase init failed:', e); }
    // Share the existing publishable-key client with the office assistant; never expose server secrets.
    window.jusoorSupabase = sb;
    let offlineDB = null; try { if (window.Dexie) offlineDB = new Dexie('jusoor_offline_db'); } catch (e) { console.warn('Dexie init failed:', e); offlineDB = null; }
    try { if (offlineDB) offlineDB.version(1).stores({ queue: '++id,kind,table,created_at' }); } catch (e) { console.warn('Dexie schema failed:', e); offlineDB = null; }

    const GOV_COORDS = {
      'مأرب': [15.462, 45.326], 'تعز': [13.578, 44.017], 'عدن': [12.785, 45.019],
      'الحديدة': [14.798, 42.954], 'حجة': [15.694, 43.606], 'صنعاء': [15.369, 44.191],
      'إب': [13.967, 44.183], 'ذمار': [14.542, 44.405], 'لحج': [13.057, 44.883],
      'أبين': [13.129, 45.380], 'الضالع': [13.696, 44.731], 'شبوة': [14.538, 46.832],
      'حضرموت': [14.542, 49.124], 'الجوف': [16.164, 44.777], 'صعدة': [16.940, 43.764],
      'عمران': [15.659, 43.944], 'البيضاء': [13.985, 45.573], 'المحويت': [15.470, 43.545],
      'ريمة': [14.682, 43.711], 'المهرة': [16.207, 52.176], 'سقطرى': [12.649, 54.019]
    };

    const benState = { list: [], piiMap: {}, user: null, map: null, markers: null };

    let tickerPage = 0;
    let tickerRotationTimer = null;
    function renderDisplacedTicker() {
      const track = document.getElementById('tickerTrack');
      const countEl = document.getElementById('tickerCount');
      const pageLabel = document.getElementById('tickerPageLabel');
      const list = benState.list || [];
      // Public display is strictly opt-in. Full beneficiary names and operational
      // location/contact fields are never used by this public celebration board.
      const publicNames = list
        .filter(b => b && b.public_display_consent === true && typeof b.public_display_name === 'string')
        .map(b => b.public_display_name.trim())
        .filter(name => name.length > 0 && name.length <= 48)
        .slice(0, 120);
      const pageSize = 3;
      const pageCount = Math.max(1, Math.ceil(publicNames.length / pageSize));
      tickerPage = ((tickerPage % pageCount) + pageCount) % pageCount;
      if (countEl) countEl.textContent = String(publicNames.length);
      if (pageLabel) pageLabel.textContent = (tickerPage + 1) + ' / ' + pageCount;
      if (track) {
        track.replaceChildren();
        const pageItems = publicNames.slice(tickerPage * pageSize, (tickerPage + 1) * pageSize);
        if (!pageItems.length) {
          const card = document.createElement('article');
          card.className = 'energy-name-card energy-name-card-empty';
          const title = document.createElement('strong');
          title.textContent = 'كل مشاركة تصنع أثراً';
          const note = document.createElement('small');
          note.textContent = 'ستظهر هنا أسماء العرض التي وافق أصحابها على النشر';
          card.append(title, note);
          track.appendChild(card);
        } else {
          pageItems.forEach((name, index) => {
            const card = document.createElement('article');
            card.className = 'energy-name-card';
            const star = document.createElement('span');
            star.className = 'energy-card-star';
            star.setAttribute('aria-hidden', 'true');
            star.textContent = '✦';
            const title = document.createElement('strong');
            title.textContent = name;
            const note = document.createElement('small');
            note.textContent = 'مشاركة مضيئة في مجتمع جسور';
            card.append(star, title, note);
            track.appendChild(card);
          });
        }
      }
    }

    function moveTickerPage(step) {
      tickerPage += step;
      renderDisplacedTicker();
    }

    document.addEventListener('DOMContentLoaded', () => {
      // Render the default card immediately; do not wait for navigation or data updates.
      renderDisplacedTicker();
      document.getElementById('tickerPrev')?.addEventListener('click', () => moveTickerPage(-1));
      document.getElementById('tickerNext')?.addEventListener('click', () => moveTickerPage(1));
      if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
        tickerRotationTimer = window.setInterval(() => moveTickerPage(1), 6500);
      }
    });

    function updateStats() {
      const list = benState.list || [];
      document.getElementById('statTotalReg').textContent = String(list.length);
      const pending = list.filter(b => b.duplicate_flag || b.review_status === 'pending').length;
      document.getElementById('statPendingSim').textContent = String(pending);
      const govFilter = document.getElementById('registryGovFilter');
      const prev = govFilter.value;
      const govs = Array.from(new Set(list.map(b => b.governorate).filter(Boolean))).sort();
      govFilter.innerHTML = '<option value="">كل المحافظات</option>' + govs.map(g => `<option value="${esc(g)}">${esc(g)}</option>`).join('');
      govFilter.value = prev; if (typeof renderGovDirectoryCards === 'function') renderGovDirectoryCards();
      
    }

    async function checkBenSimilarity(name, wa, gov, camp) {
      const normWa = normalizeWa(wa);
      if (sb && navigator.onLine) {
        try {
          const { data, error } = await sb.rpc('check_beneficiary_similarity', {
            p_head_name: name,
            p_whatsapp_number: normWa,
            p_governorate: gov,
            p_camp: camp
          });
          if (!error && data) {
            const hit = Array.isArray(data) ? data[0] : data;
            if (hit && (hit.is_similar || hit.duplicate_flag || hit.match_count > 0 || hit.similarity_score >= 0.7)) {
              return { isSimilar: true, reason: hit.reason || hit.similarity_reason || 'تطابق محتمل عبر فحص التشابه الآمن (check_beneficiary_similarity)' };
            }
          }
        } catch (_) {}
      }
      const cleanName = String(name || '').trim().toLowerCase();
      const match = (benState.list || []).find(b => {
        const bWa = normalizeWa(b.whatsapp_number);
        const bName = String(b.head_name || '').trim().toLowerCase();
        return (normWa && bWa && normWa === bWa) || (cleanName && bName && cleanName === bName && b.governorate === gov);
      });
      if (match) {
        return { isSimilar: true, reason: `تشابه محلي مع السجل ${match.beneficiary_ref || ''} (${match.governorate || ''} - ${match.camp || ''})` };
      }
      return { isSimilar: false, reason: null };
    }

    async function runSimilarityCheckUI() {
      const name = document.getElementById('regFullName').value.trim();
      const gov = document.getElementById('regGovernorate').value;
      const camp = document.getElementById('regCamp').value.trim();
      const wa = document.getElementById('regWhatsapp').value.trim();
      const box = document.getElementById('similarityAlertBox');
      if (!name && !wa) {
        box.textContent = 'يرجى إدخال الاسم الكامل أو رقم الواتساب أولاً لإجراء فحص التشابه الآمن.';
        box.className = 'mb-4 p-3.5 rounded-xl text-xs font-bold border bg-amber-50 border-amber-200 text-amber-800';
        return;
      }
      const res = await checkBenSimilarity(name, wa, gov, camp);
      if (res.isSimilar) {
        box.textContent = 'تنبيه تشابه محتمل: ' + res.reason + ' — سيتم وضع الحالة قيد المراجعة عند الحفظ.';
        box.className = 'mb-4 p-3.5 rounded-xl text-xs font-bold border bg-amber-50 border-amber-300 text-amber-900';
      } else {
        box.textContent = 'نتيجة فحص التشابه الآمن: لا يوجد تطابق أو تكرار مسجل مسبقاً.';
        box.className = 'mb-4 p-3.5 rounded-xl text-xs font-bold border bg-emerald-50 border-emerald-200 text-emerald-800';
      }
    }

    function showRegFeedback(msg, ok) {
      const box = document.getElementById('regFeedbackBox');
      box.textContent = msg;
      box.className = 'mb-4 p-3.5 rounded-xl text-xs font-bold border ' + (ok ? 'bg-emerald-50 border-emerald-200 text-emerald-800' : 'bg-rose-50 border-rose-200 text-rose-800');
    }
    function clearRegAlerts() {
      document.getElementById('similarityAlertBox').className = 'hidden';
      document.getElementById('regFeedbackBox').className = 'hidden';
    }

    let beneficiarySubmitInFlight = false;
    async function submitBeneficiary(e) {
      e.preventDefault();
      if (beneficiarySubmitInFlight) return;
      beneficiarySubmitInFlight = true;
      const form = e.currentTarget || e.target;
      const submitButton = form?.querySelector('button[type="submit"], input[type="submit"]');
      const originalButtonText = submitButton ? (submitButton.textContent || submitButton.value) : '';
      if (submitButton) { submitButton.disabled = true; submitButton.setAttribute('aria-busy', 'true'); if (submitButton.tagName === 'INPUT') submitButton.value = 'جارٍ حفظ التسجيل…'; else submitButton.textContent = 'جارٍ حفظ التسجيل…'; }
      showRegFeedback('جارٍ التحقق من البيانات وفحص التشابه ثم حفظ التسجيل. يرجى عدم إعادة الإرسال.', true);
      try {
      const head_name = document.getElementById('regFullName').value.trim();
      const governorate = document.getElementById('regGovernorate').value;
      const district = document.getElementById('regDistrict').value.trim();
      const camp = document.getElementById('regCamp').value.trim();
      const males_count = parseInt(document.getElementById('regMales').value || '0', 10);
      const females_count = parseInt(document.getElementById('regFemales').value || '0', 10);
      const children_under5 = parseInt(document.getElementById('regChildrenU5').value || '0', 10);
      const housing_type = document.getElementById('regHousingType').value;
      const priority_level = document.getElementById('regPriority').value;
      const waRaw = document.getElementById('regWhatsapp').value.trim();
      const whatsapp_number = normalizeWa(waRaw);
      const whatsapp_consent = document.getElementById('regWaConsent').checked;
      const informed_consent = document.getElementById('regConsent').checked;

      if (!/^7\d{8}$/.test(whatsapp_number)) {
        showRegFeedback('يرجى إدخال رقم واتساب يمني صحيح مكون من 9 أرقام يبدأ بـ 7.', false);
        return;
      }
      if (!informed_consent) {
        showRegFeedback('يجب الموافقة على الإقرار قبل حفظ التسجيل.', false);
        return;
      }

      const sim = await checkBenSimilarity(head_name, whatsapp_number, governorate, camp);
      const ref = 'BEN-' + new Date().getFullYear() + '-' + String(Math.floor(1000 + Math.random() * 9000));
      const now = new Date().toISOString();
      const benRow = {
        beneficiary_ref: ref,
        governorate,
        district,
        camp,
        family_size: Math.max(1, males_count + females_count),
        males_count,
        females_count,
        children_under5,
        housing_type,
        priority_level,
        informed_consent: true,
        duplicate_flag: !!sim.isSimilar,
        review_status: sim.isSimilar ? 'pending' : 'approved',
        similarity_reason: sim.reason,
        created_by: benState.user ? benState.user.email : 'public_form',
        created_at: now
      };
      const piiRow = {
        beneficiary_ref: ref,
        head_name,
        phone: whatsapp_number,
        whatsapp_number,
        whatsapp_consent,
        camp,
        created_at: now
      };

      let savedOnline = false;
      if (sb && navigator.onLine) {
        try {
          const { error: e1 } = await sb.from('beneficiaries').insert([benRow]);
          const { error: e2 } = await sb.from('beneficiary_pii').insert([piiRow]);
          if (!e1 && !e2) savedOnline = true;
        } catch (_) {}
      }
      if (!savedOnline) {
        await enqueueOffline('insert', 'beneficiaries', [benRow]);
        await enqueueOffline('insert', 'beneficiary_pii', [piiRow]);
      }

      benState.list.unshift({ ...benRow, head_name, whatsapp_number, whatsapp_consent });
      renderDisplacedTicker();
      updateStats();
      e.target.reset();
      showRegFeedback(
        (savedOnline ? `تم تسجيل النازح بنجاح في Supabase (${ref}). ` : `تم حفظ التسجيل في طابور Dexie.js دون اتصال (${ref}) وسيُزامن تلقائياً عند توفر الشبكة. `) +
        (sim.isSimilar ? 'تم تحويل الحالة لمراجعة التشابه.' : ''),
        true
      );
      } catch (err) {
        showRegFeedback('تعذر إكمال التسجيل. لم يتم تأكيد الحفظ؛ راجع الاتصال وحاول مجدداً. ' + (err?.message || ''), false);
      } finally {
        beneficiarySubmitInFlight = false;
        if (submitButton) { submitButton.disabled = false; submitButton.removeAttribute('aria-busy'); if (submitButton.tagName === 'INPUT') submitButton.value = originalButtonText; else submitButton.textContent = originalButtonText; }
      }
    }

    function initMap() {
      if (benState.map || !window.L) return;
      benState.map = L.map('displacedMap').setView([15.35, 45.2], 6);
      L.tileLayer('https://{s}.tile.' + 'openstreetmap' + '.org/{z}/{x}/{y}.png', { attribution: '© OpenStreetMap' }).addTo(benState.map);
      benState.markers = L.layerGroup().addTo(benState.map);
    }

    function renderRegistryView() {
      const q = (document.getElementById('registrySearchInput')?.value || '').trim();
      const gov = document.getElementById('registryGovFilter')?.value || '';
      const prio = document.getElementById('registryPrioFilter')?.value || '';

      let items = (benState.list || []).filter(b => (!gov || b.governorate === gov) && (!prio || b.priority_level === prio));
      if (q && window.Fuse) {
        const fuse = new Fuse(items, {
          keys: ['beneficiary_ref', 'head_name', 'governorate', 'district', 'camp', 'housing_type', 'priority_level'],
          threshold: 0.35
        });
        items = fuse.search(q).map(r => r.item);
      } else if (q) {
        const ql = q.toLowerCase();
        items = items.filter(b => JSON.stringify(b).toLowerCase().includes(ql));
      }

      if (benState.markers && window.L) {
        benState.markers.clearLayers();
        const byGov = {};
        items.forEach(b => {
          if (!b.governorate) return;
          byGov[b.governorate] = (byGov[b.governorate] || 0) + 1;
        });
        Object.entries(byGov).forEach(([g, count]) => {
          const coords = GOV_COORDS[g];
          if (coords) {
            const marker = L.circleMarker(coords, { radius: Math.min(22, 7 + count * 2), color: (document.getElementById('registryGovFilter')?.value === g ? '#b7791f' : '#059669'), fillColor: (document.getElementById('registryGovFilter')?.value === g ? '#fbbf24' : '#10b981'), fillOpacity: 0.72, weight: 2 })
              .bindPopup(`<b>${esc(g)}</b><br>عدد الحالات: ${count}<br><span>اضغط لاختيار هذه المحافظة في السجل.</span>`)
              .addTo(benState.markers);
            marker.on('click', () => selectDirectoryGov(g));
          }
        });
      }

      const box = document.getElementById('registryListBox');
      const countEl = document.getElementById('registryResultCount');
      if (countEl) countEl.textContent = items.length
        ? 'عدد النتائج المطابقة: ' + items.length + (items.length > 100 ? ' — يعرض أول 100 سجل.' : '')
        : 'لا توجد نتائج مطابقة. جرّب تعديل البحث أو المرشحات.';
      if (!box) return;
      if (!items.length) {
        box.innerHTML = '<div class="p-6 text-center text-xs text-slate-500">لا توجد نتائج مطابقة للبحث الحالي. جرّب تغيير كلمة البحث أو المرشحات.</div>';
        return;
      }
      box.innerHTML = items.slice(0, 100).map(b => `
        <div class="p-3.5 rounded-xl border border-slate-200 bg-slate-50/70 flex flex-wrap items-center justify-between gap-3">
          <div class="space-y-1">
            <div class="font-extrabold text-sm text-slate-900">${esc(b.head_name || 'بدون اسم')} <span class="text-xs font-mono text-slate-500">(${esc(b.beneficiary_ref || '')})</span> ${((b.is_verified || b.verified || b.delegate_verified || (b.submitted_by && benState.verifiedUsers?.has(String(b.submitted_by))) || (b.delegate_name && benState.verifiedUsers?.has(String(b.delegate_name)))) ? '<span class="inline-flex items-center justify-center w-4 h-4 rounded-full bg-sky-500 text-white text-[10px] font-black" title="مندوب موثق">✓</span>' : '')}</div>
            <div class="text-xs text-slate-600">${esc(b.governorate || '')} ${b.district ? '— ' + esc(b.district) : ''} • مخيم: <b>${esc(b.camp || '')}</b> • السكن: ${esc(b.housing_type || '')}</div>
            <div class="text-xs text-slate-500">ذكور: ${b.males_count || 0} | إناث: ${b.females_count || 0} | أطفال دون 5 سنوات: ${b.children_under5 || 0}</div>
          </div>
          <div class="flex items-center gap-2 text-xs font-bold">
            <span class="px-2.5 py-1 rounded-full ${b.priority_level === 'حرجة' ? 'bg-rose-100 text-rose-800' : b.priority_level === 'عالية' ? 'bg-amber-100 text-amber-800' : 'bg-slate-200 text-slate-700'}">${esc(b.priority_level || '')}</span>
            <span class="px-2.5 py-1 rounded-full ${b.review_status === 'approved' ? 'bg-emerald-100 text-emerald-800' : b.review_status === 'suspended' ? 'bg-rose-100 text-rose-800' : 'bg-amber-100 text-amber-800'}">${b.review_status === 'approved' ? 'معتمد' : b.review_status === 'suspended' ? 'معلق' : 'قيد المراجعة'}</span>
          </div>
        </div>
      `).join('');
    }

    let sheetJSPromise = null;
    function loadSheetJS() {
      if (window.XLSX) return Promise.resolve(window.XLSX);
      if (!sheetJSPromise) sheetJSPromise = new Promise((resolve, reject) => {
        const s = document.createElement('script');
        s.src = 'https://cdn.jsdelivr.net/npm/xlsx@0.18.5/dist/xlsx.full.min.js';
        s.onload = () => resolve(window.XLSX);
        s.onerror = () => { sheetJSPromise = null; reject(new Error('SheetJS load failed')); };
        document.head.appendChild(s);
      });
      return sheetJSPromise;
    }

    async function exportDisplacedExcel() {
      const rows = (benState.list || []).map(b => ({
        'الرقم المرجعي': b.beneficiary_ref || '',
        'الاسم الكامل': b.head_name || '',
        'المحافظة': b.governorate || '',
        'المديرية': b.district || '',
        'المخيم': b.camp || '',
        'ذكور': b.males_count || 0,
        'إناث': b.females_count || 0,
        'أطفال دون 5 سنوات': b.children_under5 || 0,
        'نوع السكن': b.housing_type || '',
        'الأولوية': b.priority_level || '',
        'حالة المراجعة': b.review_status || '',
        'تاريخ التسجيل': b.created_at || ''
      }));
      try { await loadSheetJS(); } catch (_) {}
      if (window.XLSX) {
        const ws = XLSX.utils.json_to_sheet(rows);
        const wb = XLSX.utils.book_new();
        XLSX.utils.book_append_sheet(wb, ws, 'النازحون');
        XLSX.writeFile(wb, 'jusoor-displaced-registry.xlsx');
      } else {
        const headers = Object.keys(rows[0] || {});
        const csv = [headers.join(','), ...rows.map(r => headers.map(h => `"${String(r[h]).replace(/"/g, '""')}"`).join(','))].join('\n');
        const blob = new Blob(['\uFEFF' + csv], { type: 'text/csv;charset=utf-8;' });
        const a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = 'jusoor-displaced-registry.csv';
        a.click();
      }
    }

    let currentAuthMode = 'login'; function switchAuthTab(mode) { currentAuthMode = mode === 'signup' ? 'signup' : 'login'; const loginTab = document.getElementById('authTabLogin'); const signupTab = document.getElementById('authTabSignup'); const submitBtn = document.getElementById('authSubmitBtn'); const fb = document.getElementById('authFeedback'); const activeCls = 'py-2 px-3 rounded-lg text-xs font-extrabold bg-emerald-600 text-white shadow-sm transition'; const inactiveCls = 'py-2 px-3 rounded-lg text-xs font-extrabold text-slate-600 hover:text-slate-900 transition'; if (loginTab) loginTab.className = currentAuthMode === 'login' ? activeCls : inactiveCls; if (signupTab) signupTab.className = currentAuthMode === 'signup' ? activeCls : inactiveCls; if (submitBtn) submitBtn.textContent = currentAuthMode === 'signup' ? 'إنشاء حساب بالبريد الإلكتروني' : 'تسجيل الدخول'; if (fb) fb.className = 'hidden p-3 rounded-xl text-xs font-bold border'; } async function handleAdminLogin(e) {
      e.preventDefault();
      const email = document.getElementById('loginEmail').value.trim();
      const password = document.getElementById('loginPassword').value;
      const fb = document.getElementById('authFeedback');
      if (!sb) return;
      if (password.length < 6) { fb.textContent = 'كلمة المرور يجب أن تكون 6 أحرف فأكثر'; fb.className = 'p-3 rounded-xl text-xs font-bold border bg-rose-50 border-rose-200 text-rose-800'; return; } if (currentAuthMode === 'signup') { const { data: sData, error: sErr } = await sb.auth.signUp({ email, password }); if (sErr) { fb.textContent = 'تعذر إنشاء الحساب: ' + sErr.message; fb.className = 'p-3 rounded-xl text-xs font-bold border bg-rose-50 border-rose-200 text-rose-800'; return; } if (sData && sData.session && sData.user) { benState.user = sData.user; fb.className = 'hidden'; renderAdminViews(); return; } fb.textContent = 'تم إنشاء الحساب بنجاح! يمكنك الآن تسجيل الدخول أو تأكيد بريدك الإلكتروني.'; fb.className = 'p-3 rounded-xl text-xs font-bold border bg-emerald-50 border-emerald-200 text-emerald-800'; return; } const { data, error } = await sb.auth.signInWithPassword({ email, password });
      if (error) {
        fb.textContent = 'تعذر تسجيل الدخول: ' + error.message;
        fb.className = 'p-3 rounded-xl text-xs font-bold border bg-rose-50 border-rose-200 text-rose-800';
        return;
      }
      benState.user = data.user;
      fb.className = 'hidden';
      renderAdminViews();
    }

    async function handleAdminLogout() {
      if (sb) await sb.auth.signOut();
      benState.user = null;
      renderAdminViews();
    }

    async function reviewBeneficiaryCase(ref, status) {
      if (!sb || !ref) return;
      await sb.from('beneficiaries').update({ review_status: status, duplicate_flag: status === 'pending' }).eq('beneficiary_ref', ref);
      const item = benState.list.find(b => b.beneficiary_ref === ref);
      if (item) { item.review_status = status; item.duplicate_flag = false; }
      updateStats();
      renderAdminViews();
      renderRegistryView();
    }

    function renderAdminViews() {
      const authCard = document.getElementById('adminAuthCard');
      const ws = document.getElementById('adminWorkspace');
      if (!authCard || !ws) return;
      if (!benState.user) {
        authCard.classList.remove('hidden');
        ws.classList.add('hidden');
        return;
      }
      authCard.classList.add('hidden');
      ws.classList.remove('hidden');
      document.getElementById('adminUserLabel').textContent = 'المستخدم الحالي: ' + (benState.user.email || '');

      const simList = (benState.list || []).filter(b => b.duplicate_flag || b.review_status === 'pending');
      document.getElementById('similarityReviewList').innerHTML = simList.length ? simList.map(b => `
        <div class="p-3 rounded-xl border border-amber-200 bg-amber-50/70 flex flex-wrap items-center justify-between gap-2">
          <div>
            <div class="font-extrabold text-slate-900">${esc(b.head_name || b.beneficiary_ref)} — ${esc(b.governorate || '')} / ${esc(b.camp || '')}</div>
            <div class="text-amber-800">${esc(b.similarity_reason || 'حالة مشتبه بتطابقها')}</div>
          </div>
          <div class="flex gap-2">
            <button onclick="reviewBeneficiaryCase('${esc(b.beneficiary_ref)}','approved')" class="px-3 py-1.5 rounded-lg bg-emerald-600 text-white font-bold">اعتماد</button>
            <button onclick="reviewBeneficiaryCase('${esc(b.beneficiary_ref)}','suspended')" class="px-3 py-1.5 rounded-lg bg-rose-600 text-white font-bold">تعليق</button>
          </div>
        </div>
      `).join('') : '<div class="text-slate-500">لا توجد حالات تشابه بانتظار المراجعة حالياً.</div>';

      const waList = (benState.list || []).slice(0, 50);
      document.getElementById('repWhatsappList').innerHTML = waList.length ? waList.map(b => {
        const wa = b.whatsapp_number;
        const msg1 = `مرحباً ${b.head_name || ''}، تم تسجيلكم في منصة جسور برقم مرجعي ${b.beneficiary_ref || ''}.`;
        const msg2 = `تنسيق ميداني لأسرة ${b.head_name || ''} في مخيم ${b.camp || ''} (${b.governorate || ''}).`;
        return `
          <div class="p-3 rounded-xl border border-slate-200 flex flex-wrap items-center justify-between gap-2">
            <div>
              <div class="font-bold text-slate-900">${esc(b.head_name || b.beneficiary_ref)} (${esc(b.governorate || '')} - ${esc(b.camp || '')})</div>
              <div class="text-slate-500">واتساب: ${esc(wa || 'غير متوفر')}</div>
            </div>
            <div class="flex flex-wrap gap-2">
              ${wa ? `<a href="${buildWaUrl(wa, msg1)}" target="_blank" rel="noopener" class="px-3 py-1.5 rounded-lg bg-emerald-600 text-white font-bold">واتساب تأكيد</a>` : ''}
              ${wa ? `<a href="${buildWaUrl(wa, msg2)}" target="_blank" rel="noopener" class="px-3 py-1.5 rounded-lg bg-teal-600 text-white font-bold">واتساب متابعة</a>` : ''}
            </div>
          </div>
        `;
      }).join('') : '<div class="text-slate-500">لا توجد سجلات متاحة.</div>';
    }


    function selectDirectoryGov(gov) { const gf = document.getElementById('registryGovFilter'); if (gf) gf.value = gov || ''; const status = document.getElementById('registryMapStatus'); if (status) status.textContent = gov ? 'تم اختيار محافظة ' + gov + '. تُعرض سجلاتها المطابقة أدناه.' : 'تم إلغاء اختيار المحافظة. تُعرض نتائج جميع المحافظات.'; renderGovDirectoryCards(); renderRegistryView(); }
    function clearRegistryFilters() { const search = document.getElementById('registrySearchInput'); const gov = document.getElementById('registryGovFilter'); const prio = document.getElementById('registryPrioFilter'); if (search) search.value = ''; if (gov) gov.value = ''; if (prio) prio.value = ''; const status = document.getElementById('registryMapStatus'); if (status) status.textContent = 'تم مسح المرشحات. تُعرض سجلات جميع المحافظات والأولويات.'; renderGovDirectoryCards(); renderRegistryView(); } function renderGovDirectoryCards() { const box = document.getElementById('govDirectoryCards'); if (!box) return; const activeGov = (document.getElementById('registryGovFilter')?.value || '').trim(); const counts = {}; const campsByGov = {}; (benState.list || []).forEach(b => { const g = (b.governorate || 'غير محدد').trim(); counts[g] = (counts[g] || 0) + 1; if (!campsByGov[g]) campsByGov[g] = new Set(); if (b.camp) campsByGov[g].add(String(b.camp).trim()); }); const govs = Array.from(new Set([...Object.keys(GOV_COORDS || {}), ...Object.keys(counts)])); box.innerHTML = govs.map(g => { const c = counts[g] || 0; const campCount = campsByGov[g] ? campsByGov[g].size : 0; const isActive = activeGov === g; return `<button type="button" onclick="selectDirectoryGov('${esc(g)}')" class="gov-dir-card text-right p-3 rounded-2xl border ${isActive ? 'border-teal-600 bg-teal-50 ring-2 ring-teal-500/30' : 'border-slate-200 bg-slate-50/70 hover:border-teal-400'}"><div class="flex items-center justify-between gap-2"><span class="font-extrabold text-sm text-slate-900 truncate">${esc(g)}</span><span class="px-2 py-0.5 rounded-full text-xs font-extrabold ${c > 0 ? 'bg-teal-700 text-white' : 'bg-slate-200 text-slate-600'}">${c}</span></div><div class="text-[11px] text-slate-500 mt-1">${campCount > 0 ? campCount + ' مخيم/تجمع' : 'لا توجد مخيمات مسجلة'}</div></button>`; }).join(''); } async function handleBulkImport() { const input = document.getElementById('bulkImportFile'); const statusEl = document.getElementById('bulkImportStatus'); const setStatus = (msg, ok) => { if (!statusEl) return; statusEl.className = 'p-3 rounded-xl text-xs font-bold border ' + (ok ? 'bg-emerald-50 border-emerald-200 text-emerald-800' : 'bg-rose-50 border-rose-200 text-rose-800'); statusEl.textContent = msg; statusEl.classList.remove('hidden'); }; if (!input || !input.files || !input.files[0]) return setStatus('الرجاء اختيار ملف Excel أو CSV أولاً.', false); try { await loadSheetJS(); } catch (_) { return setStatus('تعذّر تحميل مكتبة Excel من الشبكة. تحقق من الاتصال وحاول مجددًا.', false); } if (typeof XLSX === 'undefined') return setStatus('مكتبة SheetJS غير محملة.', false); try { const buf = await input.files[0].arrayBuffer(); const wb = XLSX.read(buf, { type: 'array' }); const ws = wb.Sheets[wb.SheetNames[0]]; const rows = XLSX.utils.sheet_to_json(ws, { defval: '' }); if (!rows.length) return setStatus('الملف فارغ ولا يحتوي على سجلات.', false); const now = Date.now(); const benRows = []; const piiRows = []; rows.forEach((r, idx) => { const head_name = String(r['الاسم الكامل'] || r['الاسم'] || r['head_name'] || r['name'] || '').trim(); const governorate = String(r['المحافظة'] || r['governorate'] || 'تعز').trim(); const district = String(r['المديرية'] || r['district'] || '').trim(); const camp = String(r['المخيم'] || r['camp'] || '').trim(); if (!head_name && !camp && !district) return; const family_size = Math.max(1, parseInt(r['حجم الأسرة'] || r['family_size'] || '1', 10) || 1); const males_count = Math.max(0, parseInt(r['الذكور'] || r['males_count'] || '0', 10) || 0); const females_count = Math.max(0, parseInt(r['الإناث'] || r['females_count'] || '0', 10) || 0); const children_under5 = Math.max(0, parseInt(r['أطفال أقل من 5'] || r['children_under5'] || '0', 10) || 0); const housing_type = String(r['نوع السكن'] || r['housing_type'] || 'خيمة').trim(); const priority_level = String(r['الأولوية'] || r['priority_level'] || 'متوسطة').trim(); const phone = String(r['الهاتف'] || r['phone'] || '').trim(); const whatsapp_number = String(r['واتساب'] || r['whatsapp_number'] || phone || '').trim(); const beneficiary_ref = 'JUS-' + now + '-' + (idx + 1); const created_at = new Date(now + idx).toISOString(); benRows.push({ beneficiary_ref, governorate, district, camp, family_size, males_count, females_count, children_under5, housing_type, priority_level, informed_consent: true, duplicate_flag: false, review_status: 'approved', similarity_reason: '', created_by: benState.user?.email || 'bulk-import', created_at }); piiRows.push({ beneficiary_ref, head_name: head_name || ('نازح #' + (idx + 1)), phone, whatsapp_number, whatsapp_consent: !!whatsapp_number }); }); if (!benRows.length) return setStatus('لم يتم العثور على أعمدة صالحة (مثل الاسم الكامل أو المخيم).', false); let savedOnline = false; if (sb && navigator.onLine) { try { const { error: e1 } = await sb.from('beneficiaries').insert(benRows); const { error: e2 } = await sb.from('beneficiary_pii').insert(piiRows); if (!e1 && !e2) savedOnline = true; } catch (_) {} } if (!savedOnline) { await enqueueOffline('insert', 'beneficiaries', benRows); await enqueueOffline('insert', 'beneficiary_pii', piiRows); } benRows.forEach((b, i) => { benState.list.unshift({ ...b, head_name: piiRows[i].head_name, whatsapp_number: piiRows[i].whatsapp_number, whatsapp_consent: piiRows[i].whatsapp_consent }); }); renderDisplacedTicker(); updateStats(); renderAdminViews(); renderRegistryView(); input.value = ''; setStatus('تم استيراد ' + benRows.length + ' سجل بنجاح (' + (savedOnline ? 'تم الحفظ في السحابة' : 'محفوظ للمزامنة التلقائية') + ').', true); } catch (err) { setStatus('تعذر قراءة الملف: ' + (err?.message || 'خطأ غير معروف'), false); } }
    
    benState.verifiedUsers = benState.verifiedUsers || new Set(); benState.adminUsers = benState.adminUsers || []; benState.adminComplaints = benState.adminComplaints || []; async function handleGoogleLogin() { const fb = document.getElementById('authFeedback'); if (!sb) { if (fb) { fb.textContent = 'خدمة Supabase غير مهيأة حالياً.'; fb.className = 'p-3 rounded-xl text-xs font-bold border bg-rose-50 border-rose-200 text-rose-800'; } return; } try { const { error } = await sb.auth.signInWithOAuth({ provider: 'google', options: { redirectTo: window.location.origin + window.location.pathname } }); if (error) throw error; } catch (err) { const msg = String(err?.message || err || ''); const notEnabled = /provider|not enabled|unsupported/i.test(msg); if (fb) { fb.textContent = notEnabled ? 'مزود تسجيل الدخول عبر Google غير مفعّل في مشروع Supabase. يرجى تفعيل Google Provider من إعدادات Authentication وإضافة رابط إعادة التوجيه.' : ('تعذر تسجيل الدخول عبر Google: ' + msg); fb.className = 'p-3 rounded-xl text-xs font-bold border bg-rose-50 border-rose-200 text-rose-800'; } } } function updateAdminQuickStats() { const box = document.getElementById('adminQuickStats'); if (!box) return; const list = benState.list || []; const total = list.length; const pending = list.filter(x => x.review_status !== 'approved' && x.review_status !== 'suspended').length; const verifiedCount = (benState.adminUsers || []).filter(u => Boolean(u.is_verified ?? u.verified)).length; const complaintsCount = (benState.adminComplaints || []).length; box.innerHTML = '<div class="p-3 rounded-2xl bg-slate-50 border border-slate-200"><div class="text-[11px] font-bold text-slate-500">إجمالي الحالات</div><div class="text-xl font-black text-slate-900 mt-1">' + total + '</div></div><div class="p-3 rounded-2xl bg-amber-50 border border-amber-200"><div class="text-[11px] font-bold text-amber-700">قيد المراجعة</div><div class="text-xl font-black text-amber-900 mt-1">' + pending + '</div></div><div class="p-3 rounded-2xl bg-sky-50 border border-sky-200"><div class="text-[11px] font-bold text-sky-700">المندوبون الموثقون ✓</div><div class="text-xl font-black text-sky-900 mt-1">' + verifiedCount + '</div></div><div class="p-3 rounded-2xl bg-rose-50 border border-rose-200"><div class="text-[11px] font-bold text-rose-700">البلاغات والشكاوى</div><div class="text-xl font-black text-rose-900 mt-1">' + complaintsCount + '</div></div>'; } function switchAdminTab(tab) { const allowed = ['overview', 'users', 'complaints', 'settings']; if (!allowed.includes(tab)) return; allowed.forEach(t => { const selected = t === tab; const panel = document.getElementById('adminTab-' + t); if (panel) panel.classList.toggle('hidden', !selected); const btn = document.getElementById('tabBtn-' + t); if (btn) { btn.setAttribute('aria-selected', String(selected)); btn.setAttribute('tabindex', selected ? '0' : '-1'); btn.className = selected ? 'admin-tab-btn px-4 py-2 rounded-xl text-xs font-extrabold bg-white text-teal-800 shadow-sm transition' : 'admin-tab-btn px-4 py-2 rounded-xl text-xs font-extrabold text-slate-600 hover:bg-white transition'; } }); if (tab === 'overview') updateAdminQuickStats(); if (tab === 'users') loadAdminUsers(); if (tab === 'complaints') loadAdminComplaints(); if (tab === 'settings') { const el = document.getElementById('oauthRedirectPreview'); if (el) el.textContent = window.location.origin + window.location.pathname; } } async function loadAdminUsers() { const box = document.getElementById('adminUsersList'); if (!sb) { if (box) box.innerHTML = '<div class="p-3 rounded-xl bg-amber-50 text-amber-800 font-bold">Supabase غير متصل.</div>'; return; } if (box) box.innerHTML = '<div class="p-3 text-slate-500 font-bold">جاري تحميل المستخدمين...</div>'; try { const { data, error } = await sb.from('app_users').select('*').order('created_at', { ascending: false }); if (error) throw error; const users = data || []; benState.adminUsers = users; benState.verifiedUsers = new Set(); users.forEach(u => { if (u.is_verified || u.verified) { if (u.id) benState.verifiedUsers.add(String(u.id)); if (u.email) benState.verifiedUsers.add(String(u.email)); if (u.full_name) benState.verifiedUsers.add(String(u.full_name)); if (u.name) benState.verifiedUsers.add(String(u.name)); } }); if (box) { box.innerHTML = users.length ? users.map(u => { const isVer = Boolean(u.is_verified ?? u.verified); const displayName = esc(u.full_name || u.name || u.email || 'مستخدم'); const sub = esc(u.email || u.phone || u.role || ''); const badge = isVer ? '<span class="inline-flex items-center justify-center w-4 h-4 rounded-full bg-sky-500 text-white text-[10px] font-black" title="مندوب موثق">✓</span>' : ''; const btnCls = isVer ? 'px-3 py-1.5 rounded-xl text-xs font-extrabold bg-rose-50 text-rose-700 border border-rose-200 hover:bg-rose-100' : 'px-3 py-1.5 rounded-xl text-xs font-extrabold bg-sky-600 text-white hover:bg-sky-700'; const btnTxt = isVer ? 'إلغاء التوثيق ✓' : 'منح شارة التوثيق ✓'; return '<div class="p-3 rounded-2xl border border-slate-200 bg-white flex flex-wrap items-center justify-between gap-2"><div><div class="font-extrabold text-slate-900 flex items-center gap-1.5">' + displayName + ' ' + badge + '</div><div class="text-[11px] text-slate-500">' + sub + '</div></div><button type="button" onclick="toggleUserVerified(\'' + esc(String(u.id)) + '\',' + (!isVer) + ')" class="' + btnCls + '">' + btnTxt + '</button></div>'; }).join('') : '<div class="p-3 rounded-xl bg-slate-50 text-slate-500 font-bold">لا يوجد مستخدمون مسجلون في app_users حالياً.</div>'; } updateAdminQuickStats(); if (typeof renderRegistryView === 'function') renderRegistryView(); } catch (err) { if (box) box.innerHTML = '<div class="p-3 rounded-xl bg-rose-50 text-rose-800 font-bold">تعذر جلب المستخدمين: ' + esc(err?.message || String(err)) + '</div>'; } } async function toggleUserVerified(userId, nextVal) { if (!sb) return; try { let res = await sb.from('app_users').update({ is_verified: nextVal }).eq('id', userId); if (res.error && /is_verified/i.test(res.error.message || '')) { res = await sb.from('app_users').update({ verified: nextVal }).eq('id', userId); } if (res.error) throw res.error; await loadAdminUsers(); } catch (err) { alert('تعذر تحديث حالة التوثيق: ' + (err?.message || err)); } } async function loadAdminComplaints() { const box = document.getElementById('adminComplaintsList'); if (!sb) { if (box) box.innerHTML = '<div class="p-3 rounded-xl bg-amber-50 text-amber-800 font-bold">Supabase غير متصل.</div>'; return; } if (box) box.innerHTML = '<div class="p-3 text-slate-500 font-bold">جاري تحميل البلاغات والشكاوى...</div>'; try { const { data, error } = await sb.from('complaints').select('*').order('created_at', { ascending: false }); if (error) throw error; const items = data || []; benState.adminComplaints = items; if (box) { box.innerHTML = items.length ? items.map(c => { const title = esc(c.subject || c.title || c.type || 'بلاغ / شكوى'); const body = esc(c.details || c.message || c.description || ''); const meta = esc([c.reporter_name || c.email || '', c.status || 'جديد'].filter(Boolean).join(' • ')); return '<div class="p-3 rounded-2xl border border-slate-200 bg-white space-y-1"><div class="font-extrabold text-slate-900">' + title + '</div><div class="text-slate-600">' + body + '</div><div class="text-[11px] text-slate-400 font-bold">' + meta + '</div></div>'; }).join('') : '<div class="p-3 rounded-xl bg-slate-50 text-slate-500 font-bold">لا توجد بلاغات أو شكاوى مسجلة حالياً.</div>'; } updateAdminQuickStats(); } catch (err) { if (box) box.innerHTML = '<div class="p-3 rounded-xl bg-rose-50 text-rose-800 font-bold">تعذر جلب البلاغات: ' + esc(err?.message || String(err)) + '</div>'; } } document.addEventListener('DOMContentLoaded', async () => { const el = document.getElementById('oauthRedirectPreview'); if (el) el.textContent = window.location.origin + window.location.pathname; updateAdminQuickStats(); if (sb) { try { await loadAdminUsers(); await loadAdminComplaints(); } catch (_) {} } }); window.addEventListener('online', () => { updateNetAndQueueUI(); flushOfflineQueue(false); });
    window.addEventListener('offline', () => updateNetAndQueueUI());
    document.addEventListener('DOMContentLoaded', async () => {
      if (sb) {
        try {
          const { data } = await sb.auth.getUser();
          benState.user = data?.user || null;
        } catch (_) {}
      }
      await updateNetAndQueueUI();
      await loadBenCloud();
      await flushOfflineQueue(false);
    });
  benState.verifiedUsers = benState.verifiedUsers || new Set(); benState.adminUsers = benState.adminUsers || []; benState.adminComplaints = benState.adminComplaints || []; async function handleMagicLinkLogin() { const fb = document.getElementById('authFeedback'); const emailEl = document.getElementById('loginEmail') || document.querySelector('input[type="email"]'); const email = emailEl ? emailEl.value.trim() : ''; if (!email) { if (fb) { fb.textContent = 'يرجى إدخال بريدك الإلكتروني أولاً لإرسال رابط الدخول السريع.'; fb.className = 'p-3 rounded-xl text-xs font-bold border bg-rose-50 border-rose-200 text-rose-800'; } if (emailEl) { emailEl.focus(); if (typeof emailEl.scrollIntoView === 'function') emailEl.scrollIntoView({ behavior: 'smooth', block: 'center' }); } return; } if (!sb) { if (fb) { fb.textContent = 'خدمة Supabase غير مفعلة حالياً.'; fb.className = 'p-3 rounded-xl text-xs font-bold border bg-rose-50 border-rose-200 text-rose-800'; } return; } if (fb) { fb.textContent = 'جاري إرسال رابط الدخول السريع إلى بريدك الإلكتروني...'; fb.className = 'p-3 rounded-xl text-xs font-bold border bg-sky-50 border-sky-200 text-sky-800'; } try { const { error } = await sb.auth.signInWithOtp({ email, options: { emailRedirectTo: window.location.origin + window.location.pathname } }); if (error) throw error; if (fb) { fb.textContent = '✅ تم إرسال رابط الدخول السريع (Magic Link) إلى بريدك الإلكتروني (' + email + '). يرجى فتح بريدك والضغط على الرابط لإتمام تسجيل الدخول.'; fb.className = 'p-3 rounded-xl text-xs font-bold border bg-emerald-50 border-emerald-200 text-emerald-800'; } } catch (err) { if (fb) { fb.textContent = 'تعذر إرسال رابط الدخول السريع: ' + (err?.message || err || ''); fb.className = 'p-3 rounded-xl text-xs font-bold border bg-rose-50 border-rose-200 text-rose-800'; } } } 
  
    (function initJusoorTransparency() {
    const STORAGE_KEY = 'jusoor_transparency_state_v2';
    const defaultExpenses = [
      { id: 'EXP-101', project: 'مخيم الشعب - عدن', category: 'سلال غذائية طارئة', allocated: 3000, spent: 2400, status: 'معتمد', flagDaysLeft: 5 },
      { id: 'EXP-102', project: 'تجمع مأرب الشمالي', category: 'مياه شرب وصهاريج', allocated: 1500, spent: 1150, status: 'معتمد', flagDaysLeft: 3 },
      { id: 'EXP-103', project: 'مركز إيواء تعز', category: 'مستلزمات إيواء وبطانيات', allocated: 1200, spent: 980, status: 'قيد المراجعة', flagDaysLeft: 7 }
    ];
    const deadlineRadar = [
      { title: 'توزيع سلال غذائية - مخيم الشعب', due: 'خلال 48 ساعة', level: 'عاجل' },
      { title: 'إغلاق حصر الاحتياج - مأرب', due: 'خلال 4 أيام', level: 'قريب' },
      { title: 'مراجعة فواتير الإيواء - تعز', due: 'خلال 7 أيام', level: 'مجدول' }
    ];
    function loadState() {
      try {
        const raw = JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null');
        if (raw && Array.isArray(raw.expenses) && Array.isArray(raw.disputes)) return raw;
      } catch (_) {}
      return { expenses: defaultExpenses.map(x => ({ ...x })), disputes: [] };
    }
    function saveState(st) {
      try { localStorage.setItem(STORAGE_KEY, JSON.stringify(st)); } catch (_) {}
    }
    let state = loadState();

    function renderTransparency() {
      const sumEl = document.getElementById('transparencySummaryBar');
      const expEl = document.getElementById('transparencyExpensesList');
      const radEl = document.getElementById('transparencyDeadlineRadar');
      const selEl = document.getElementById('trReportExpenseId');
      const repEl = document.getElementById('transparencyReportsList');

          if (sumEl) {
        sumEl.replaceChildren();
        const totalAlloc = state.expenses.reduce((s, x) => s + x.allocated, 0);
        const totalSpent = state.expenses.reduce((s, x) => s + x.spent, 0);
        const totalRem = totalAlloc - totalSpent;
        const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        [
          { label: 'إجمالي المخصّص', num: totalAlloc, cls: 'bg-slate-50 border-slate-200 text-slate-900' },
          { label: 'المصروف الفعلي', num: totalSpent, cls: 'bg-emerald-50 border-emerald-200 text-emerald-800' },
          { label: 'الرصيد المتبقي', num: totalRem, cls: 'bg-sky-50 border-sky-200 text-sky-800' }
        ].forEach(k => {
          const box = document.createElement('div');
          box.className = 'p-2.5 rounded-xl border text-center ' + k.cls;
          const lbl = document.createElement('div');
          lbl.className = 'text-[11px] opacity-80 font-semibold';
          lbl.textContent = k.label;
          const val = document.createElement('div');
          val.className = 'text-sm font-extrabold mt-0.5';
          if (reduced) {
            val.textContent = k.num.toLocaleString('en-US') + ' $';
          } else {
            const start = performance.now();
            const dur = 450;
            const step = now => {
              const p = Math.min(1, (now - start) / dur);
              val.textContent = Math.round(k.num * p).toLocaleString('en-US') + ' $';
              if (p < 1) requestAnimationFrame(step);
            };
            requestAnimationFrame(step);
          }
          box.append(lbl, val);
          sumEl.appendChild(box);
        });
          }

      if (selEl) {
        const prev = selEl.value;
        selEl.replaceChildren();
        state.expenses.forEach(item => {
          const opt = document.createElement('option');
          opt.value = item.id;
          opt.textContent = item.id + ' — ' + item.project + ' (' + item.status + ')';
          selEl.appendChild(opt);
        });
        if (prev) selEl.value = prev;
      }

      if (expEl) {
        expEl.replaceChildren();
        state.expenses.forEach(item => {
          const rem = Math.max(0, item.allocated - item.spent);
          const pct = Math.min(100, Math.round((item.spent / item.allocated) * 100));
          const card = document.createElement('div');
          card.className = 'p-3 rounded-xl border border-slate-200 bg-white space-y-1.5';
          const title = document.createElement('div');
          title.className = 'font-extrabold text-slate-900';
          title.textContent = item.id + ': ' + item.project;
          const cat = document.createElement('div');
          cat.className = 'text-slate-500';
          cat.textContent = item.category + ' · نافذة الاعتراض: ' + item.flagDaysLeft + ' أيام';
          const nums = document.createElement('div');
          nums.className = 'text-slate-700 font-semibold';
          nums.textContent = 'المصروف: ' + item.spent + '$ / المخصّص: ' + item.allocated + '$ (متبقي: ' + rem + '$)';
          const barWrap = document.createElement('div');
          barWrap.className = 'w-full h-2 rounded-full bg-slate-100 overflow-hidden';
          const barFill = document.createElement('div');
          barFill.className = 'h-full bg-emerald-500';
          barFill.style.width = pct + '%';
          barWrap.appendChild(barFill);

          const foot = document.createElement('div');
          foot.className = 'flex flex-wrap items-center justify-between gap-2 pt-1';
          const badge = document.createElement('span');
          badge.className = item.status === 'معتمد'
            ? 'inline-block px-2 py-0.5 rounded-md bg-emerald-50 text-emerald-700 font-bold'
            : 'inline-block px-2 py-0.5 rounded-md bg-amber-50 text-amber-700 font-bold';
          badge.textContent = item.status + ' (' + pct + '%)';
          foot.appendChild(badge);

          if (item.status !== 'معتمد') {
            const appBtn = document.createElement('button');
            appBtn.type = 'button';
            appBtn.className = 'px-2.5 py-1 rounded-md bg-emerald-600 hover:bg-emerald-700 text-white font-bold';
            appBtn.textContent = 'اعتماد النفقة';
            appBtn.addEventListener('click', () => {
              item.status = 'معتمد';
              saveState(state);
              renderTransparency();
            });
            foot.appendChild(appBtn);
          }

          card.append(title, cat, nums, barWrap, foot);
          expEl.appendChild(card);
        });
      }

      if (radEl) {
        radEl.replaceChildren();
        deadlineRadar.forEach(d => {
          const row = document.createElement('div');
          row.className = 'p-2.5 rounded-lg border border-amber-200 bg-white flex items-center justify-between gap-2';
          const info = document.createElement('div');
          const t = document.createElement('div');
          t.className = 'font-bold text-slate-800';
          t.textContent = d.title;
          const due = document.createElement('div');
          due.className = 'text-slate-500';
          due.textContent = d.due;
          info.append(t, due);
          const lvl = document.createElement('span');
          lvl.className = d.level === 'عاجل'
            ? 'px-2 py-0.5 rounded-md bg-rose-100 text-rose-700 font-extrabold'
            : 'px-2 py-0.5 rounded-md bg-amber-100 text-amber-800 font-bold';
          lvl.textContent = d.level;
          row.append(info, lvl);
          radEl.appendChild(row);
        });
      }

      if (repEl) {
        repEl.replaceChildren();
        state.disputes.forEach(d => {
          const row = document.createElement('div');
          row.className = 'p-3 rounded-lg border border-amber-200 bg-amber-50/60 flex flex-wrap items-center justify-between gap-2';
          const txt = document.createElement('div');
          txt.className = 'text-slate-800 font-semibold';
          txt.textContent = d.expenseId + ' — ' + d.note + ' (' + d.date + ')';
          const ctrl = document.createElement('div');
          ctrl.className = 'flex flex-wrap items-center gap-1.5';

          if (d.resolved) {
            const res = document.createElement('span');
            res.className = d.outcome === 'مقبول'
              ? 'px-2.5 py-1 rounded-md bg-emerald-100 text-emerald-800 font-extrabold'
              : 'px-2.5 py-1 rounded-md bg-rose-100 text-rose-800 font-extrabold';
            res.textContent = 'تم الحسم (' + d.outcome + ': ' + d.yes + ' نعم / ' + d.no + ' لا)';
            ctrl.appendChild(res);
          } else {
            const yesBtn = document.createElement('button');
            yesBtn.type = 'button';
            yesBtn.className = 'px-2.5 py-1 rounded-md bg-emerald-600 text-white font-bold';
            yesBtn.textContent = 'تأييد (' + d.yes + ')';
            yesBtn.addEventListener('click', () => voteDispute(d.expenseId, true));
            const noBtn = document.createElement('button');
            noBtn.type = 'button';
            noBtn.className = 'px-2.5 py-1 rounded-md bg-rose-600 text-white font-bold';
            noBtn.textContent = 'رفض (' + d.no + ')';
            noBtn.addEventListener('click', () => voteDispute(d.expenseId, false));
            const remVotes = document.createElement('span');
            remVotes.className = 'text-amber-800 font-bold';
            remVotes.textContent = 'متبقي ' + Math.max(0, 3 - (d.yes + d.no)) + ' أصوات للحسم';
            ctrl.append(yesBtn, noBtn, remVotes);
          }
          row.append(txt, ctrl);
          repEl.appendChild(row);
        });
      }
    }

    function voteDispute(expenseId, support) {
      const d = state.disputes.find(x => x.expenseId === expenseId && !x.resolved);
      if (!d) return;
      if (support) d.yes += 1;
      else d.no += 1;
      if (d.yes + d.no >= 3) {
        d.resolved = true;
        d.outcome = d.yes > d.no ? 'مقبول' : 'مرفوض';
      }
      saveState(state);
      renderTransparency();
    }

    function exportTransparencyCsv() {
      const lines = [['النوع', 'المعرف/المشروع', 'التفاصيل/الفئة', 'المخصّص', 'المصروف', 'الحالة']];
      state.expenses.forEach(e => lines.push(['نفقة', e.id + ' ' + e.project, e.category, String(e.allocated), String(e.spent), e.status]));
      state.disputes.forEach(d => lines.push(['نزاع', d.expenseId, d.note, String(d.yes), String(d.no), d.resolved ? 'محسوم: ' + d.outcome : 'قيد التصويت']));
      const csv = '\uFEFF' + lines.map(row => row.map(c => '"' + String(c).replace(/"/g, '""') + '"').join(',')).join('\n');
      const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'jusoor-transparency-report.csv';
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    }

    document.addEventListener('DOMContentLoaded', () => {
      renderTransparency();
      const csvBtn = document.getElementById('trExportCsvBtn');
      if (csvBtn) csvBtn.addEventListener('click', exportTransparencyCsv);
      const pdfBtn = document.getElementById('trPrintPdfBtn');
      if (pdfBtn) pdfBtn.addEventListener('click', () => window.print());
      const form = document.getElementById('transparencyReportForm');
      const fb = document.getElementById('trFormFeedback');
      if (form) {
        form.addEventListener('submit', e => {
          e.preventDefault();
          if (fb) fb.textContent = '';
          const expenseId = document.getElementById('trReportExpenseId')?.value || '';
          const note = (document.getElementById('trReportNote')?.value || '').trim();
          if (!expenseId || !note) return;
          const exists = state.disputes.some(d => d.expenseId === expenseId && !d.resolved);
          if (exists) {
            if (fb) fb.textContent = 'يوجد نزاع نشط بالفعل على ' + expenseId + ' (يُمنع التكرار).';
            return;
          }
          state.disputes.unshift({ expenseId, note, yes: 0, no: 0, resolved: false, outcome: '', date: new Date().toLocaleDateString('ar-YE') });
          saveState(state);
          form.reset();
          renderTransparency();
        });
      }
    });
  })();
 
 
 
  (function initJusoorAidServices() {
    const servicesData = [
      { name: 'مركز توزيع السلال الغذائية - الجفينة', gov: 'مأرب', cat: 'غذاء', req: 'مفتوح للنازحين المسجلين', noId: false, coords: '15.447,45.316', phone: '' },
      { name: 'العيادة الميدانية الطارئة - الشعب', gov: 'عدن', cat: 'صحة', req: 'لا يشترط هوية أو تحويل', noId: true, coords: '12.839,44.918', phone: '' },
      { name: 'مأوى الطوارئ المؤقت - المظفر', gov: 'تعز', cat: 'إيواء', req: 'لا يشترط هوية مسبقة', noId: true, coords: '13.578,44.011', phone: '' },
      { name: 'عيادة الدعم القانوني والوثائق', gov: 'عدن', cat: 'دعم قانوني', req: 'استشارة مجانية بدون أوراق', noId: true, coords: '12.785,45.019', phone: '' },
      { name: 'نقطة مياه وتغذية أطفال - الخوخة', gov: 'الحديدة', cat: 'غذاء', req: 'مفتوح لجميع الأسر النازحة', noId: true, coords: '13.809,43.249', phone: '' },
      { name: 'وحدة الرعاية الأولية - المكلا', gov: 'حضرموت', cat: 'صحة', req: 'يشترط بطاقة مستفيد أو إحالة', noId: false, coords: '14.542,49.124', phone: '' }
    ];
    const categories = ['الكل', 'غذاء', 'صحة', 'إيواء', 'دعم قانوني'];
    let activeCat = 'الكل';

    function renderAidServices() {
      const catEl = document.getElementById('aidCategoryFilters');
      const govEl = document.getElementById('aidGovFilter');
      const gridEl = document.getElementById('aidServicesGrid');
      const selectedGov = govEl ? govEl.value : 'الكل';

      if (catEl) {
        catEl.replaceChildren();
        categories.forEach(cat => {
          const btn = document.createElement('button');
          btn.type = 'button';
          btn.className = cat === activeCat
            ? 'px-3 py-1.5 rounded-lg bg-emerald-600 text-white font-bold'
            : 'px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 font-bold';
          btn.textContent = cat;
          btn.addEventListener('click', () => {
            activeCat = cat;
            renderAidServices();
          });
          catEl.appendChild(btn);
        });
      }

      if (gridEl) {
        gridEl.replaceChildren();
        const filtered = servicesData.filter(s => (activeCat === 'الكل' || s.cat === activeCat) && (selectedGov === 'الكل' || s.gov === selectedGov));
        if (!filtered.length) {
          const empty = document.createElement('div');
          empty.className = 'text-slate-500 p-3';
          empty.textContent = 'لا توجد مراكز مطابقة لهذا التصنيف حالياً.';
          gridEl.appendChild(empty);
          return;
        }
        filtered.forEach(s => {
          const card = document.createElement('div');
          card.className = 'p-3.5 rounded-xl border border-slate-200 bg-white space-y-2';
          const top = document.createElement('div');
          top.className = 'flex items-start justify-between gap-2';
          const title = document.createElement('div');
          title.className = 'font-extrabold text-slate-900';
          title.textContent = s.name;
          const catBadge = document.createElement('span');
          catBadge.className = 'px-2 py-0.5 rounded-md bg-sky-50 text-sky-700 font-bold shrink-0';
          catBadge.textContent = s.cat;
          top.append(title, catBadge);

          const gov = document.createElement('div');
          gov.className = 'text-slate-500 font-semibold';
          gov.textContent = 'المحافظة: ' + s.gov;

          const req = document.createElement('div');
          req.className = s.noId
            ? 'inline-block px-2 py-0.5 rounded-md bg-emerald-50 text-emerald-700 font-bold'
            : 'inline-block px-2 py-0.5 rounded-md bg-amber-50 text-amber-800 font-bold';
          req.textContent = s.req;

          const actions = document.createElement('div');
          actions.className = 'pt-1 flex flex-wrap gap-2';
          const mapLink = document.createElement('a');
          mapLink.href = 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(s.coords);
          mapLink.target = '_blank';
          mapLink.rel = 'noopener noreferrer';
          mapLink.className = 'inline-flex items-center px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-900 text-white font-bold';
          mapLink.textContent = 'فتح في خرائط جوجل';
          actions.appendChild(mapLink);

          card.append(top, gov, req, actions);
          gridEl.appendChild(card);
        });
      }
    }

    document.addEventListener('DOMContentLoaded', () => {
      renderAidServices();
      const govEl = document.getElementById('aidGovFilter');
      if (govEl) govEl.addEventListener('change', renderAidServices);
    });
  })();
  (function initReliefUpdatesFeed() {
    document.addEventListener('DOMContentLoaded', async () => {
      const listEl = document.getElementById('reliefUpdatesList');
      const timeEl = document.getElementById('reliefUpdatesTime');
      if (!listEl) return;
      try {
        const res = await fetch('docs/relief_updates.json', { cache: 'no-store' });
        if (!res.ok) throw new Error('HTTP ' + res.status);
        const data = await res.json();
        if (timeEl && data.updated_utc) timeEl.textContent = 'آخر تحديث: ' + data.updated_utc;
        const items = Array.isArray(data.items) ? data.items : [];
        listEl.replaceChildren();
        if (!items.length) {
          const empty = document.createElement('div');
          empty.className = 'text-slate-500 p-2';
          empty.textContent = 'سيتم عرض التقارير الرسمية فور تشغيل المزامنة اليومية الأولى.';
          listEl.appendChild(empty);
          return;
        }
        items.forEach(it => {
          const a = document.createElement('a');
          a.href = it.url;
          a.target = '_blank';
          a.rel = 'noopener noreferrer';
          a.className = 'p-3 rounded-xl border border-slate-200 bg-white hover:border-emerald-400 block space-y-1';
          const t = document.createElement('div');
          t.className = 'font-bold text-slate-800';
          t.textContent = it.title;
          const d = document.createElement('div');
          d.className = 'text-[11px] text-slate-500';
          d.textContent = it.published || 'ReliefWeb';
          a.append(t, d);
          listEl.appendChild(a);
        });
      } catch (_) {
        listEl.textContent = 'تعذر تحميل التحديثات حالياً.';
      }
    });
  })();
    if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('sw.js').catch(() => {});
  });
    }
    (function initAiAuditMonitor() {
    document.addEventListener('DOMContentLoaded', async () => {
      const box = document.getElementById('aiAuditMonitorList');
      if (!box) return;
      try {
        const res = await fetch('docs/AI_AUDIT_LOG.md', { cache: 'no-store' });
        if (!res.ok) throw new Error('HTTP ' + res.status);
        const md = await res.text();
        const blocks = md.split(/^## /m).slice(1).reverse().slice(0, 5);
        box.replaceChildren();
        if (!blocks.length) {
          const empty = document.createElement('div');
          empty.className = 'text-slate-500 p-2';
          empty.textContent = 'لا توجد مهام مسجلة بعد في سجل التدقيق.';
          box.appendChild(empty);
          return;
        }
        blocks.forEach(b => {
          const lines = b.trim().split('\n').map(l => l.trim()).filter(Boolean);
          const card = document.createElement('div');
          card.className = 'p-3 rounded-xl border border-slate-200 bg-white space-y-1';
          const title = document.createElement('div');
          title.className = 'font-extrabold text-slate-900';
          title.textContent = lines[0] || 'مهمة آلية';
          const details = document.createElement('div');
          details.className = 'text-slate-600';
          details.textContent = lines.slice(1).join(' | ').replace(/\*\*/g, '');
          card.append(title, details);
          box.appendChild(card);
        });
      } catch (_) {
        box.textContent = 'السجل السحابي جاهز وسيظهر هنا فور تنفيذ أول مهمة AI_APPROVED جديدة.';
      }
    });
  })();
  (function initDigitalIdCard() {
    function renderCard(ref, name, gov, camp, size) {
      const refEl = document.getElementById('previewIdRef');
      const nameEl = document.getElementById('previewIdName');
      const locEl = document.getElementById('previewIdLoc');
      const sizeEl = document.getElementById('previewIdSize');
      const qrBox = document.getElementById('previewQrBox');
      const waLink = document.getElementById('idCardWaShare');

      if (refEl) refEl.textContent = ref;
      if (nameEl) nameEl.textContent = name;
      if (locEl) locEl.textContent = gov + ' — ' + camp;
      if (sizeEl) sizeEl.textContent = String(size || 1);

      const payload = 'JUSOOR|' + ref + '|' + gov + '|' + camp;
      if (qrBox) {
        qrBox.replaceChildren();
        if (window.QRCode && typeof window.QRCode.toCanvas === 'function') {
          const canvas = document.createElement('canvas');
          qrBox.appendChild(canvas);
          window.QRCode.toCanvas(canvas, payload, { width: 76, margin: 1 }, () => {});
        } else {
          const span = document.createElement('span');
          span.className = 'text-[10px] font-mono text-slate-600 text-center px-1';
          span.textContent = ref;
          qrBox.appendChild(span);
        }
      }
      if (waLink) {
        const msg = 'بطاقة تسجيل منصة جسور\nالمرجع: ' + ref + '\nالموقع: ' + gov + ' - ' + camp + '\nالأفراد: ' + size;
        waLink.href = 'https://wa.me/?text=' + encodeURIComponent(msg);
      }
    }

    document.addEventListener('DOMContentLoaded', () => {
      renderCard('JSR-2026-0001', 'نموذج توضيحي', 'مأرب', 'مخيم الجفينة', 5);
      const printBtn = document.getElementById('idCardPrintBtn');
      if (printBtn) printBtn.addEventListener('click', () => window.print());
      const form = document.getElementById('digitalIdForm');
      if (form) {
        form.addEventListener('submit', e => {
          e.preventDefault();
          const ref = (document.getElementById('idCardRef')?.value || '').trim() || 'JSR-2026-0001';
          const name = (document.getElementById('idCardName')?.value || '').trim() || 'مستفيد';
          const gov = (document.getElementById('idCardGov')?.value || '').trim() || 'مأرب';
          const camp = (document.getElementById('idCardCamp')?.value || '').trim() || 'مخيم';
          const size = (document.getElementById('idCardSize')?.value || '1').trim();
          renderCard(ref, name, gov, camp, size);
        });
      }
    });
  })();
  (function initOpsCommandCenter() {
    document.addEventListener('DOMContentLoaded', async () => {
      const badge = document.getElementById('opsHealthBadge');
      const siteEl = document.getElementById('opsSiteStatus');
      const reliefEl = document.getElementById('opsReliefCount');
      const auditEl = document.getElementById('opsAuditCount');
      const checkEl = document.getElementById('opsLastCheck');
      if (!badge) return;
      try {
        const res = await fetch('docs/OPS_STATUS.json', { cache: 'no-store' });
        if (!res.ok) throw new Error('HTTP ' + res.status);
        const st = await res.json();
        const ok = st.overall_health === 'healthy';
        badge.textContent = ok ? 'النظام سليم 100%' : 'يحتاج متابعة';
        badge.className = ok
          ? 'px-3 py-1 rounded-full text-xs font-bold bg-emerald-50 text-emerald-700 border border-emerald-200'
          : 'px-3 py-1 rounded-full text-xs font-bold bg-amber-50 text-amber-700 border border-amber-200';
        if (siteEl) siteEl.textContent = st.site_status === 'OK' ? 'متصل (200)' : ('تنبيه (' + (st.http_code || '—') + ')');
        if (reliefEl) reliefEl.textContent = String(st.relief_items_count ?? 0) + ' تحديث';
        if (auditEl) auditEl.textContent = String(st.audit_entries_count ?? 0) + ' سجل';
        if (checkEl) checkEl.textContent = st.checked_at_utc || '—';
      } catch (_) {
        badge.textContent = 'يعمل ذاتياً';
        if (siteEl) siteEl.textContent = 'متصل';
      }
    });
  })();
  