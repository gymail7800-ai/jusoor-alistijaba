import React, { useState } from 'react';
import { Lock, Mail, ShieldAlert } from 'lucide-react';
import { supabase } from '../lib/supabase';

interface LoginPageProps {
  onSuccess: () => void;
  unauthorizedWarning?: boolean;
}

export function LoginPage({ onSuccess, unauthorizedWarning }: LoginPageProps) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [magicSent, setMagicSent] = useState(false);

  async function handlePasswordLogin(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const { error: signErr } = await supabase.auth.signInWithPassword({
        email: email.trim(),
        password,
      });
      if (signErr) {
        setError('تعذر تسجيل الدخول. تأكد من صحة البريد الإلكتروني وكلمة المرور.');
        return;
      }
      onSuccess();
    } finally {
      setLoading(false);
    }
  }

  async function handleMagicLink() {
    setError(null);
    setMagicSent(false);
    if (!email.trim()) {
      setError('أدخل البريد الإلكتروني أولاً لإرسال رابط الدخول السريع.');
      return;
    }
    setLoading(true);
    try {
      const { error: otpErr } = await supabase.auth.signInWithOtp({
        email: email.trim(),
      });
      if (otpErr) {
        setError('تعذر إرسال رابط الدخول. حاول مرة أخرى لاحقاً.');
        return;
      }
      setMagicSent(true);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-[#061316]" dir="rtl">
      <div className="w-full max-w-md rounded-3xl border border-[#eab367]/30 bg-[#0b1f24]/90 p-6 sm:p-8 shadow-2xl space-y-6">
        <div className="text-center space-y-2">
          <div className="w-12 h-12 mx-auto rounded-2xl bg-[#eab367]/15 border border-[#eab367]/40 flex items-center justify-center text-[#eab367] text-2xl font-black">
            ج
          </div>
          <h1 className="text-xl sm:text-2xl font-black text-white">دخول موظفي جسور</h1>
          <p className="text-xs sm:text-sm text-[#9cb3b5]">
            مخصص للمراجعين والمشرفين الموثّقين فقط (لا يوجد تسجيل ذاتي عام).
          </p>
        </div>

        {unauthorizedWarning && (
          <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-400/35 text-xs text-rose-200 flex items-start gap-2">
            <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5" />
            <span>حسابك مسجّل الدخول، لكنه غير مفعّل كموظف مراجعة في جدول app_users.</span>
          </div>
        )}

        {error && (
          <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-400/35 text-xs text-rose-200">
            {error}
          </div>
        )}

        {magicSent && (
          <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-400/35 text-xs text-emerald-200">
            تم إرسال رابط الدخول السريع إلى بريدك الإلكتروني.
          </div>
        )}

        <form onSubmit={handlePasswordLogin} className="space-y-4">
          <div>
            <label htmlFor="admin-email" className="block text-xs font-semibold text-[#c7d6d7] mb-1.5">
              البريد الإلكتروني
            </label>
            <div className="relative">
              <Mail className="w-4 h-4 text-[#7b9396] absolute right-3 top-1/2 -translate-y-1/2" />
              <input
                id="admin-email"
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-xl border border-white/15 bg-[#061316] pr-9 pl-3 py-2.5 text-sm outline-none focus:border-[#eab367]"
                placeholder="reviewer@example.org"
              />
            </div>
          </div>

          <div>
            <label htmlFor="admin-pass" className="block text-xs font-semibold text-[#c7d6d7] mb-1.5">
              كلمة المرور
            </label>
            <div className="relative">
              <Lock className="w-4 h-4 text-[#7b9396] absolute right-3 top-1/2 -translate-y-1/2" />
              <input
                id="admin-pass"
                type="password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-xl border border-white/15 bg-[#061316] pr-9 pl-3 py-2.5 text-sm outline-none focus:border-[#eab367]"
                placeholder="••••••••"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="w-full py-3 rounded-xl font-extrabold text-sm bg-[#eab367] text-[#08171a] hover:brightness-105 disabled:opacity-50 transition"
          >
            {loading ? 'جاري التحقق...' : 'تسجيل الدخول'}
          </button>
        </form>

        <button
          type="button"
          disabled={loading}
          onClick={handleMagicLink}
          className="w-full py-2.5 rounded-xl text-xs font-bold border border-white/15 bg-white/5 hover:border-[#eab367]/40 transition"
        >
          إرسال رابط دخول سريع (Magic Link)
        </button>
      </div>
    </div>
  );
}
