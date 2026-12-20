import React, { useCallback, useEffect, useState } from 'react';
import { supabase, verifyStaffSession } from './lib/supabase';
import { listRegistrationRequests, RegistrationRequestRow } from './lib/dataProvider';
import { Layout } from './components/Layout';
import { LoginPage } from './components/LoginPage';
import { KanbanBoard } from './components/KanbanBoard';
import { RequestDetail } from './components/RequestDetail';

export default function App() {
  const [authState, setAuthState] = useState<'loading' | 'login' | 'unauthorized' | 'ready'>('loading');
  const [userEmail, setUserEmail] = useState<string | undefined>(undefined);
  const [requests, setRequests] = useState<RegistrationRequestRow[]>([]);
  const [selected, setSelected] = useState<RegistrationRequestRow | null>(null);
  const [loadingList, setLoadingList] = useState(false);
  const [listError, setListError] = useState<string | null>(null);

  const checkAuth = useCallback(async () => {
    setAuthState('loading');
    const res = await verifyStaffSession();
    if (!res.authorized) {
      setUserEmail(res.user?.email ?? undefined);
      setAuthState(res.reason === 'not_verified_staff' ? 'unauthorized' : 'login');
      return;
    }
    setUserEmail(res.user?.email ?? undefined);
    setAuthState('ready');
  }, []);

  const loadRequests = useCallback(async () => {
    setLoadingList(true);
    setListError(null);
    try {
      const rows = await listRegistrationRequests();
      setRequests(rows);
    } catch (err) {
      setListError(err instanceof Error ? err.message : 'تعذر تحميل الطلبات.');
    } finally {
      setLoadingList(false);
    }
  }, []);

  useEffect(() => {
    checkAuth();
  }, [checkAuth]);

  useEffect(() => {
    if (authState === 'ready') {
      loadRequests();
    }
  }, [authState, loadRequests]);

  async function handleLogout() {
    await supabase.auth.signOut();
    setSelected(null);
    setRequests([]);
    setAuthState('login');
  }

  if (authState === 'loading') {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#061316] text-sm text-[#9cb3b5]" dir="rtl">
        جاري التحقق من صلاحية الموظف...
      </div>
    );
  }

  if (authState === 'login' || authState === 'unauthorized') {
    return (
      <LoginPage
        unauthorizedWarning={authState === 'unauthorized'}
        onSuccess={checkAuth}
      />
    );
  }

  return (
    <Layout
      userEmail={userEmail}
      loading={loadingList}
      onRefresh={loadRequests}
      onLogout={handleLogout}
    >
      {listError && (
        <div className="mb-4 p-3 rounded-xl bg-rose-500/10 border border-rose-400/35 text-xs text-rose-200">
          {listError}
        </div>
      )}

      {selected ? (
        <RequestDetail
          request={selected}
          onBack={() => setSelected(null)}
          onReviewed={loadRequests}
        />
      ) : (
        <KanbanBoard requests={requests} onSelect={setSelected} />
      )}
    </Layout>
  );
}
