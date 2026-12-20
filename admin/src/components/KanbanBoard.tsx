import React, { useMemo, useState } from 'react';
import { Search, MapPin, AlertCircle } from 'lucide-react';
import {
  RegistrationRequestRow,
  RequestStatus,
  STATUS_LABELS,
  STATUS_ORDER,
} from '../lib/dataProvider';

interface KanbanBoardProps {
  requests: RegistrationRequestRow[];
  onSelect: (req: RegistrationRequestRow) => void;
}

const BADGE_CLASSES: Record<RequestStatus, string> = {
  submitted: 'border-sky-400/35 bg-sky-500/10 text-sky-200',
  under_review: 'border-amber-400/35 bg-amber-500/10 text-amber-200',
  needs_info: 'border-violet-400/35 bg-violet-500/10 text-violet-200',
  approved: 'border-emerald-400/35 bg-emerald-500/10 text-emerald-200',
  rejected: 'border-rose-400/35 bg-rose-500/10 text-rose-200',
};

export function KanbanBoard({ requests, onSelect }: KanbanBoardProps) {
  const [query, setQuery] = useState('');
  const [govFilter, setGovFilter] = useState('all');

  const governorates = useMemo(() => {
    const set = new Set<string>();
    requests.forEach((r) => {
      if (r.governorate) set.add(r.governorate);
    });
    return Array.from(set);
  }, [requests]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return requests.filter((r) => {
      const matchGov = govFilter === 'all' || r.governorate === govFilter;
      const matchQ =
        !q ||
        r.tracking_code.toLowerCase().includes(q) ||
        (r.governorate ?? '').toLowerCase().includes(q) ||
        (r.camp ?? '').toLowerCase().includes(q);
      return matchGov && matchQ;
    });
  }, [requests, query, govFilter]);

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row gap-3 items-stretch sm:items-center justify-between">
        <div className="relative flex-1 max-w-md">
          <Search className="w-4 h-4 text-[#7b9396] absolute right-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="بحث برقم المتابعة أو المحافظة أو المخيم..."
            className="w-full rounded-xl border border-white/15 bg-[#0b1f24] pr-9 pl-3 py-2.5 text-sm outline-none focus:border-[#eab367]"
          />
        </div>

        <select
          value={govFilter}
          onChange={(e) => setGovFilter(e.target.value)}
          className="rounded-xl border border-white/15 bg-[#0b1f24] px-3 py-2.5 text-xs font-bold outline-none focus:border-[#eab367]"
        >
          <option value="all">كل المحافظات ({requests.length})</option>
          {governorates.map((g) => (
            <option key={g} value={g}>
              {g}
            </option>
          ))}
        </select>
      </div>

      {/* Horizontal scroll on narrow mobile, full grid on desktop */}
      <div className="flex lg:grid lg:grid-cols-5 gap-3 overflow-x-auto pb-2 snap-x">
        {STATUS_ORDER.map((status) => {
          const items = filtered.filter((r) => r.status === status);
          return (
            <section
              key={status}
              className="min-w-[260px] lg:min-w-0 snap-start rounded-2xl border border-white/10 bg-[#0b1f24]/80 p-3 flex flex-col gap-2.5"
            >
              <header className="flex items-center justify-between pb-2 border-b border-white/10">
                <h2 className="text-xs font-extrabold text-white">{STATUS_LABELS[status]}</h2>
                <span className={`text-[11px] font-bold px-2 py-0.5 rounded-full border ${BADGE_CLASSES[status]}`}>
                  {items.length}
                </span>
              </header>

              {items.length === 0 ? (
                <div className="text-[11px] text-[#7b9396] py-8 text-center">
                  لا توجد طلبات
                </div>
              ) : (
                items.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => onSelect(item)}
                    className="w-full text-right p-3 rounded-xl border border-white/10 bg-[#0f282e] hover:border-[#eab367]/50 transition space-y-1.5"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-xs font-black text-[#eab367]">
                        {item.tracking_code}
                      </span>
                      {item.priority_level === 'high' && (
                        <span className="inline-flex items-center gap-0.5 text-[10px] px-1.5 py-0.5 rounded bg-rose-500/15 text-rose-200 border border-rose-400/30">
                          <AlertCircle className="w-3 h-3" />
                          عاجل
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-[#d2e0e1] flex items-center gap-1">
                      <MapPin className="w-3.5 h-3.5 text-[#9cb3b5] shrink-0" />
                      <span className="truncate">{item.governorate ?? 'غير محدد'}</span>
                    </div>
                    {item.camp && (
                      <div className="text-[11px] text-[#9cb3b5] truncate">{item.camp}</div>
                    )}
                  </button>
                ))
              )}
            </section>
          );
        })}
      </div>
    </div>
  );
}
