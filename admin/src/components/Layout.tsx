import React from 'react';
import { LogOut, LayoutDashboard, RefreshCw, ShieldCheck } from 'lucide-react';

interface LayoutProps {
  userEmail?: string;
  onRefresh: () => void;
  onLogout: () => void;
  loading?: boolean;
  children: React.ReactNode;
}

export function Layout({ userEmail, onRefresh, onLogout, loading, children }: LayoutProps) {
  return (
    <div className="min-h-screen flex flex-col bg-[#061316] text-[#f4f7f6]" dir="rtl">
      <header className="sticky top-0 z-30 border-b border-white/10 bg-[#081a1e]/90 backdrop-blur-md">
        <div className="max-w-7xl mx-auto px-4 h-16 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-9 h-9 rounded-xl bg-[#eab367]/15 border border-[#eab367]/40 flex items-center justify-center text-[#eab367] font-black">
              ج
            </div>
            <div className="min-w-0">
              <h1 className="font-extrabold text-sm sm:text-base truncate">
                لوحة مراجعة جسور
              </h1>
              <p className="text-[11px] text-[#9cb3b5] flex items-center gap-1 truncate">
                <ShieldCheck className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                <span>موظف موثّق • {userEmail ?? 'RLS Active'}</span>
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={onRefresh}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-bold border border-white/15 bg-white/5 hover:border-[#eab367]/50 transition-colors"
              aria-label="تحديث الطلبات"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin text-[#eab367]' : ''}`} />
              <span className="hidden sm:inline">تحديث</span>
            </button>
            <button
              type="button"
              onClick={onLogout}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-bold border border-rose-400/30 bg-rose-500/10 text-rose-200 hover:bg-rose-500/20 transition-colors"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">خروج</span>
            </button>
          </div>
        </div>
      </header>

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 py-5 pb-20 sm:pb-8">
        {children}
      </main>

      {/* Mobile bottom status bar inspired by shadcn-admin mobile UX */}
      <nav className="sm:hidden fixed bottom-0 inset-x-0 z-30 border-t border-white/10 bg-[#081a1e]/95 backdrop-blur-md px-4 py-2 flex items-center justify-around text-[11px] text-[#9cb3b5]">
        <div className="flex items-center gap-1.5 text-[#eab367] font-bold">
          <LayoutDashboard className="w-4 h-4" />
          <span>الطلبات (Kanban)</span>
        </div>
        <div className="flex items-center gap-1.5">
          <ShieldCheck className="w-4 h-4 text-emerald-400" />
          <span>محمي بـ RLS</span>
        </div>
      </nav>
    </div>
  );
}
