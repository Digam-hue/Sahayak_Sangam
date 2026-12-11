import { apiRequest } from "./client";
import { VerifiedCaseClosePayload } from "./reports";

export type CaseStatus =
  | "VERIFICATION_PENDING"
  | "APPROVED"
  | "REUNITED"
  | "CLOSED"
  | "CANCELLED";

export interface ReunificationCaseItem {
  id: string;
  event_id: string;
  case_ref: string;
  missing_report_id?: string | null;
  found_report_id: string;
  member_id?: string | null;
  origin_helpdesk_id: string;
  current_helpdesk_id: string;
  assigned_officer_id?: string | null;
  status: CaseStatus;
  is_escalated: boolean;
  escalation_reason?: string | null;
  version: number;
  closed_at?: string | null;
  created_at: string;
  updated_at: string;
  missing_report_ref?: string | null;
  found_report_ref?: string | null;
  subject_name?: string | null;
  reg_id?: string | null;
  qr_tag_ref?: string | null;
  guardian_name?: string | null;
  guardian_phone?: string | null;
  last_seen_zone?: string | null;
  last_found_zone?: string | null;
  last_found_lat?: number | null;
  last_found_lng?: number | null;
  last_found_at?: string | null;
  current_helpdesk_name?: string | null;
  current_helpdesk_zone?: string | null;
}

export interface ReunificationCaseDetail extends ReunificationCaseItem {
  found_report_ref: string;
  verifications: Array<{
    id: string;
    verification_method: string;
    evidence_summary: string;
    outcome: string;
    notes?: string | null;
    verified_at: string;
    handover_recipient_name?: string | null;
    handover_recipient_rel?: string | null;
    handover_at?: string | null;
  }>;
  notes: Array<{
    id: string;
    note_text: string;
    is_internal: boolean;
    created_at: string;
  }>;
  events: Array<{
    id: string;
    event_type: string;
    from_state?: string | null;
    to_state?: string | null;
    reason?: string | null;
    created_at: string;
  }>;
}

export interface FamilyCaseSummary {
  id: string;
  case_ref: string;
  missing_report_id: string;
  status: CaseStatus;
  is_escalated: boolean;
  current_helpdesk_name: string;
  current_helpdesk_zone: string;
  updated_at: string;
}

export interface AuditLogItem {
  id: string;
  actor_role: string;
  action: string;
  entity_type: string;
  entity_id: string;
  audit_metadata: Record<string, unknown>;
  created_at: string;
}

export function reviewMatchCandidate(
  candidateId: string,
  payload: { decision: "ACCEPT" | "REJECT"; reason?: string }
): Promise<{ candidate_id: string; candidate_status: string; case?: ReunificationCaseItem | null }> {
  return apiRequest(`/staff/matches/${candidateId}/review`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listStaffCases(params?: {
  status?: string;
  escalated_only?: boolean;
}): Promise<ReunificationCaseItem[]> {
  const sp = new URLSearchParams();
  if (params?.status) sp.set("status", params.status);
  if (params?.escalated_only) sp.set("escalated_only", "true");
  const qs = sp.toString();
  return apiRequest(`/staff/reunification-cases${qs ? `?${qs}` : ""}`);
}

export function getCaseDetail(caseId: string): Promise<ReunificationCaseDetail> {
  return apiRequest(`/staff/cases/${caseId}`);
}

export function initiateCaseFromFound(payload: {
  found_report_id: string;
  notes?: string;
}): Promise<ReunificationCaseItem> {
  return apiRequest("/staff/reunification-cases", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function verifyCase(
  caseId: string,
  payload: {
    verification_method: string;
    evidence_summary: string;
    outcome: "APPROVED" | "REJECTED" | "MORE_INFO";
    notes?: string;
  }
): Promise<{ case: ReunificationCaseItem }> {
  return apiRequest(`/staff/cases/${caseId}/verify`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function completeHandover(
  caseId: string,
  payload: {
    handover_recipient_name: string;
    handover_recipient_rel: string;
    notes?: string;
    close_case?: boolean;
  }
): Promise<ReunificationCaseItem> {
  return apiRequest(`/staff/cases/${caseId}/handover`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function closeStaffReunificationCase(
  caseId: string,
  payload: VerifiedCaseClosePayload
): Promise<ReunificationCaseItem> {
  return apiRequest(`/staff/cases/${caseId}/close`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function unlinkCase(
  caseId: string,
  payload: { reason: string }
): Promise<ReunificationCaseItem> {
  return apiRequest(`/staff/cases/${caseId}/unlink`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function escalateCase(
  caseId: string,
  payload: { reason: string }
): Promise<ReunificationCaseItem> {
  return apiRequest(`/staff/cases/${caseId}/escalate`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function addCaseNote(
  caseId: string,
  payload: { note_text: string; is_internal?: boolean }
): Promise<{ id: string }> {
  return apiRequest(`/staff/cases/${caseId}/notes`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listFamilyCases(): Promise<FamilyCaseSummary[]> {
  return apiRequest("/family/cases");
}

export function listAuditLogs(action?: string): Promise<AuditLogItem[]> {
  const qs = action ? `?action=${encodeURIComponent(action)}` : "";
  return apiRequest(`/admin/audit-logs${qs}`);
}
