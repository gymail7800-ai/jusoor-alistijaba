import React, { useEffect, useState } from 'react';
import { ArrowRight, Lock, Users, Package, MessageSquare, History } from 'lucide-react';
import {
  AuditLogRow,
  FamilyMemberRow,
  getRequestDetails,
  RegistrationRequestRow,
  RequestMessageRow,
  RequestNeedRow,
  RequestPiiRow,
  RequestStatus,
  reviewDisplacedRequest,
  STATUS_LABELS,
  STATUS_ORDER,
} from '../lib/dataProvider';

interface RequestDetailProps {
  request: RegistrationRequestRow;
  onBack: () => void;
  onReviewed: () => void;
}

type DetailTab = 'pii' | 'members' | 'needs' | 'messages' | 'audit';

export function RequestDetail({ request, onBack, onReviewed }: RequestDetailProps) {
  const [tab, setTab] = useState<DetailTab>('pii');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [pii, setPii] = useState<RequestPiiRow | null>(null);
  const [members, setMembers] = useState<FamilyMemberRow[]>([]);
  const [needs, setNeeds] = useState<RequestNeedRow[]>([]);
  const [messages, setMessages] = useState<RequestMessageRow[]>([]);
  const [audit, setAudit] = useState<AuditLogRow[]>([]);

  const [nextStatus, setNextStatus] = useState<RequestStatus>(request.status);
  const [note, setNote] = useState('');
  const [saving, setSaving] = useState(false);
  const [saveMsg, setSaveMsg] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    getRequestDetails(request.id)
      .then((res) => {
        if (!active) return;
        setPii(res.pii);
        setMembers(res.members);
        setNeeds(res.needs);
        setMessages(res.messages);
        setAudit(res.audit);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : 'تعذر تحميل تفاصيل الطلب.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [request.id]);

  async function handleSaveDecision(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSaveMsg(null);
    setSaving(true);
    try {
      await reviewDisplacedRequest(request.id, nextStatus, note);
      setSaveMsg('تم توثيق القرار البشري بنجاح في سجل التدقيق.');
      setNote('');
      onReviewed();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'تعذر حفظ القرار.');
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-5">
      <button
        type="button"
        onClick={onBack}
        className="inline-flex items-center gap-1.5 text-xs font-bold text-[#eab367] hover:underline"
      >
        <ArrowRight className="w-4 h-4" />
        <span>العودة إلى لوحة الطلبات</span>
      </button>

      <div className="rounded-3xl border border-white/10 bg-[#0b1f24] p-5 sm:p-6 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3 pb-4 border-b border-white/10">
          <div>
            <div className="text-xs text-[#9cb3b5]">رقم المتابعة</div>
            <h2 className="font-mono text-2xl font-black text-[#eab367]">
              {request.tracking_code}
            </h2>
          </div>
          <span className="px-3 py-1 rounded-full text-xs font-bold border border-[#eab367]/40 bg-[#eab367]/10 text-[#eab367]">
            {STATUS_LABELS[request.status]}
          </span>
        </div>

        {/* Sub-tabs */}
        <div className="flex flex-wrap gap-2">
          {([
            ['pii', 'البيانات الشخصية', Lock],
            ['members', `الأسرة (${members.length})`, Users],
            ['needs', `الاحتياجات (${needs.length})`, Package],
            ['messages', `المراسلات (${messages.length})`, MessageSquare],
            ['audit', `التدقيق (${audit.length})`, History],
          ] as const).map(([key, label, Icon]) => (
            <button
              key={key}
              type="button"
              onClick={() => setTab(key)}
              className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-bold border transition ${
                tab === key
                  ? 'border-[#eab367] bg-[#eab367]/15 text-[#eab367]'
                  : 'border-white/10 bg-[#061316] text-[#9cb3b5] hover:text-white'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              <span>{label}</span>
            </button>
          ))}
        </div>

        {loading && <div className="text-xs text-[#9cb3b5] py-4">جاري تحميل التفاصيل...</div>}
        {error && (
          <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-400/35 text-xs text-rose-200">
            {error}
          </div>
        )}
        {saveMsg && (
          <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-400/35 text-xs text-emerald-200">
            {saveMsg}
          </div>
        )}

        {!loading && tab === 'pii' && (
          <div className="grid sm:grid-cols-2 gap-3 text-sm p-4 rounded-2xl bg-[#061316] border border-white/10">
            <div><span className="text-[#9cb3b5]">اسم رب الأسرة: </span><strong>{pii?.head_name ?? 'غير متوفر'}</strong></div>
            <div><span className="text-[#9cb3b5]">رقم الهاتف: </span><strong className="font-mono">{pii?.phone ?? 'غير متوفر'}</strong></div>
            <div><span className="text-[#9cb3b5]">المحافظة: </span><strong>{request.governorate ?? 'غير محدد'}</strong></div>
            <div><span className="text-[#9cb3b5]">الموقع / المخيم: </span><strong>{request.camp ?? 'غير محدد'}</strong></div>
            {request.notes && (
              <div className="sm:col-span-2 pt-2 border-t border-white/10 text-xs text-[#d2e0e1]">
                <span className="text-[#9cb3b5]">ملاحظات الطلب: </span>{request.notes}
              </div>
            )}
          </div>
        )}

        {!loading && tab === 'members' && (
          <div className="space-y-2 text-xs">
            {members.length === 0 ? (
              <p className="text-[#9cb3b5]">لا يوجد أفراد مسجلون إضافياً.</p>
            ) : (
              members.map((m) => (
                <div key={m.id} className="p-3 rounded-xl bg-[#061316] border border-white/10 flex justify-between">
                  <span>{m.full_name ?? 'فرد'} • {m.relation ?? 'قريب'}</span>
                  <span className="text-[#9cb3b5]">{m.age ?? '-'} سنة</span>
                </div>
              ))
            )}
          </div>
        )}

        {!loading && tab === 'needs' && (
          <div className="space-y-2 text-xs">
            {needs.length === 0 ? (
              <p className="text-[#9cb3b5]">لا توجد احتياجات مسجلة.</p>
            ) : (
              needs.map((n) => (
                <div key={n.id} className="p-3 rounded-xl bg-[#061316] border border-white/10 flex justify-between">
                  <strong className="text-[#eab367]">{n.category}</strong>
                  <span className="text-[#9cb3b5]">{n.urgency ?? ''}</span>
                </div>
              ))
            )}
          </div>
        )}

        {!loading && tab === 'messages' && (
          <div className="space-y-2 text-xs">
            {messages.length === 0 ? (
              <p className="text-[#9cb3b5]">لا توجد رسائل حتى الآن.</p>
            ) : (
              messages.map((msg) => (
                <div key={msg.id} className="p-3 rounded-xl bg-[#061316] border border-white/10 space-y-1">
                  <div className="text-[#eab367] font-bold">{msg.sender_role ?? 'مستخدم'}</div>
                  <div className="text-[#d2e0e1]">{msg.message ?? msg.body ?? ''}</div>
                </div>
              ))
            )}
          </div>
        )}

        {!loading && tab === 'audit' && (
          <div className="space-y-2 text-xs">
            {audit.length === 0 ? (
              <p className="text-[#9cb3b5]">لا توجد قيود تدقيق مسجلة بعد.</p>
            ) : (
              audit.map((a) => (
                <div key={a.id} className="p-3 rounded-xl bg-[#061316] border border-white/10 space-y-1">
                  <div className="font-mono text-[#eab367]">
                    {a.previous_status ?? '-'} ← {a.new_status ?? '-'}
                  </div>
                  <div className="text-[#d2e0e1]">{a.note ?? 'بدون ملاحظة'}</div>
                </div>
              ))
            )}
          </div>
        )}

        {/* Human-in-the-loop audited review form */}
        <form onSubmit={handleSaveDecision} className="pt-4 border-t border-white/10 space-y-3">
          <h3 className="text-sm font-extrabold text-white">تسجيل قرار المراجعة البشرية (موثّق عبر RPC)</h3>
          <div className="grid sm:grid-cols-3 gap-3">
            <select
              value={nextStatus}
              onChange={(e) => setNextStatus(e.target.value as RequestStatus)}
              className="rounded-xl border border-white/15 bg-[#061316] px-3 py-2.5 text-sm outline-none focus:border-[#eab367]"
            >
              {STATUS_ORDER.map((s) => (
                <option key={s} value={s}>
                  {STATUS_LABELS[s]}
                </option>
              ))}
            </select>
            <input
              type="text"
              required
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="سبب القرار (إلزامي للتدقيق)..."
              className="sm:col-span-2 rounded-xl border border-white/15 bg-[#061316] px-3 py-2.5 text-sm outline-none focus:border-[#eab367]"
            />
          </div>
          <button
            type="submit"
            disabled={saving}
            className="px-6 py-2.5 rounded-xl text-sm font-extrabold bg-[#eab367] text-[#08171a] hover:brightness-105 disabled:opacity-50"
          >
            {saving ? 'جاري التوثيق...' : 'اعتماد وحفظ القرار'}
          </button>
        </form>
      </div>
    </div>
  );
}
