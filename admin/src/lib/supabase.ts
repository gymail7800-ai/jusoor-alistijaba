import { createClient } from '@supabase/supabase-js';

// Public publishable key only. NEVER place service_role keys in frontend code.
export const SUPABASE_URL = 'https://qqblgfwujlvvngknaqow.supabase.co';
export const SUPABASE_PUBLISHABLE_KEY =
  'sb_publishable_DX-RX0_67fsD6Il4KBC_w_oZ2hHjuM';

export const supabase = createClient(SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, {
  auth: {
    persistSession: true,
    autoRefreshToken: true,
  },
});

export async function verifyStaffSession() {
  const { data: userData, error: userErr } = await supabase.auth.getUser();
  if (userErr || !userData.user) {
    return { authorized: false as const, reason: 'no_session' as const, user: null };
  }

  const { data: isStaff, error: rpcErr } = await supabase.rpc('is_verified_portal_staff');
  if (rpcErr || !isStaff) {
    return {
      authorized: false as const,
      reason: 'not_verified_staff' as const,
      user: userData.user,
    };
  }

  return { authorized: true as const, reason: null, user: userData.user };
}
