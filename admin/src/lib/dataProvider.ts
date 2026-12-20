import { supabase } from './supabase';

export type RequestStatus =
  | 'submitted'
  | 'under_review'
  | 'needs_info'
  | 'approved'
  | 'rejected';

export interface RegistrationRequestRow {
  id: string;
  tracking_code: string;
  status: RequestStatus;
  governorate: string | null;
  district: string | null;
  camp: string | null;
  housing_type: string | null;
  priority_level: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface RequestPiiRow {
  request_id: string;
  head_name: string | null;
  phone: string | null;
}

export interface FamilyMemberRow {
  id: string;
  request_id: string;
  full_name?: string | null;
  relation?: string | null;
  age?: number | null;
  special_need?: boolean | null;
}

export interface RequestNeedRow {
  id: string;
  request_id: string;
  category: string;
  urgency: string | null;
  details: string | null;
}

export interface RequestMessageRow {
  id: string;
  request_id: string;
  sender_role?: string | null;
  message?: string | null;
  body?: string | null;
  created_at: string;
}

export interface AuditLogRow {
  id: string;
  request_id: string;
  previous_status?: string | null;
  new_status?: string | null;
  note?: string | null;
  actor_id?: string | null;
  created_at: string;
}

export const STATUS_LABELS: Record<RequestStatus, string> = {
  submitted: 'جديد',
  under_review: 'قيد المراجعة',
  needs_info: 'بانتظار معلومات',
  approved: 'معتمد بشرياً',
  rejected: 'مرفوض',
};

export const STATUS_ORDER: RequestStatus[] = [
  'submitted',
  'under_review',
  'needs_info',
  'approved',
  'rejected',
];

/**
 * Fetches non-PII list of registration requests for the Kanban board.
 * Sensitive PII (request_pii) is intentionally NOT fetched here.
 */
export async function listRegistrationRequests(): Promise<RegistrationRequestRow[]> {
  const { data, error } = await supabase
    .from('registration_requests')
    .select(
      'id, tracking_code, status, governorate, district, camp, housing_type, priority_level, notes, created_at, updated_at'
    )
    .order('created_at', { ascending: false });

  if (error) {
    throw new Error(`تعذر تحميل قائمة الطلبات: ${error.message}`);
  }
  return (data ?? []) as RegistrationRequestRow[];
}

/**
 * Fetches full details including isolated request_pii ONLY when a verified
 * staff reviewer explicitly opens a specific request card.
 */
export async function getRequestDetails(requestId: string) {
  const [piiRes, membersRes, needsRes, messagesRes, auditRes] = await Promise.all([
    supabase
      .from('request_pii')
      .select('request_id, head_name, phone')
      .eq('request_id', requestId)
      .maybeSingle(),
    supabase.from('family_members').select('*').eq('request_id', requestId),
    supabase.from('request_needs').select('*').eq('request_id', requestId),
    supabase
      .from('request_messages')
      .select('*')
      .eq('request_id', requestId)
      .order('created_at', { ascending: true }),
    supabase
      .from('request_audit_log')
      .select('*')
      .eq('request_id', requestId)
      .order('created_at', { ascending: false }),
  ]);

  if (piiRes.error) throw new Error(`خطأ قراءة البيانات الحساسة: ${piiRes.error.message}`);
  if (membersRes.error) throw new Error(`خطأ قراءة أفراد الأسرة: ${membersRes.error.message}`);
  if (needsRes.error) throw new Error(`خطأ قراءة الاحتياجات: ${needsRes.error.message}`);
  if (messagesRes.error) throw new Error(`خطأ قراءة المراسلات: ${messagesRes.error.message}`);
  if (auditRes.error) throw new Error(`خطأ قراءة سجل التدقيق: ${auditRes.error.message}`);

  return {
    pii: (piiRes.data ?? null) as RequestPiiRow | null,
    members: (membersRes.data ?? []) as FamilyMemberRow[],
    needs: (needsRes.data ?? []) as RequestNeedRow[],
    messages: (messagesRes.data ?? []) as RequestMessageRow[],
    audit: (auditRes.data ?? []) as AuditLogRow[],
  };
}

/**
 * Transitions status exclusively through the audited RPC function.
 * Direct UPDATE / DELETE on registration_requests from frontend is prohibited.
 */
export async function reviewDisplacedRequest(
  requestId: string,
  newStatus: RequestStatus,
  note: string
) {
  const trimmed = note.trim();
  if (!trimmed) {
    throw new Error('يجب إدخال سبب واضح أو ملاحظة قبل اعتماد تغيير الحالة.');
  }

  const { data, error } = await supabase.rpc('staff_review_displaced_request', {
    p_request_id: requestId,
    p_new_status: newStatus,
    p_note: trimmed,
  });

  if (error) {
    throw new Error(`تعذر تنفيذ قرار المراجعة: ${error.message}`);
  }
  return data;
}
