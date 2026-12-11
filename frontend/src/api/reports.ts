import { apiRequest } from "./client";
import { TagScanLocationPayload, TagScanLocationResponse } from "./qrFamily";

export type ReportStatus =
  | "OPEN"
  | "SEARCHING"
  | "POTENTIAL_MATCH"
  | "LINKED"
  | "VERIFICATION_PENDING"
  | "REUNITED"
  | "CLOSED";

export interface MissingReportItem {
  id: string;
  event_id: string;
  report_ref: string;
  member_id?: string | null;
  family_id?: string | null;
  subject_name?: string | null;
  approx_age?: number | null;
  gender?: string | null;
  preferred_lang: string;
  last_seen_zone: string;
  last_seen_at: string;
  clothing_desc?: string | null;
  identifying_desc?: string | null;
  notes?: string | null;
  status: ReportStatus;
  is_escalated: boolean;
  priority: "NORMAL" | "HIGH" | "URGENT";
  version: number;
  has_active_disclosure: boolean;
  last_found_zone?: string | null;
  last_found_lat?: number | null;
  last_found_lng?: number | null;
  last_found_at?: string | null;
  reg_id?: string | null;
  qr_tag_ref?: string | null;
  guardian_name?: string | null;
  guardian_phone?: string | null;
  emergency_contacts?: Array<{
    name: string;
    phone_e164: string;
    relationship_label: string;
  }>;
  linked_case_id?: string | null;
  linked_case_ref?: string | null;
  linked_case_status?: string | null;
  created_at: string;
}

export interface FoundReportItem {
  id: string;
  event_id: string;
  report_ref: string;
  receiving_helpdesk_id: string;
  current_helpdesk_id: string;
  confirmed_member_id?: string | null;
  scanned_qr_tag_id?: string | null;
  identity_status: "UNKNOWN" | "PARTIAL" | "LINKED" | "VERIFIED";
  observed_name?: string | null;
  approx_age?: number | null;
  gender?: string | null;
  spoken_lang: string;
  found_zone: string;
  found_at: string;
  clothing_desc?: string | null;
  identifying_desc?: string | null;
  custody_status: "AT_HELPDESK" | "MEDICAL_CARE" | "POLICE_CUSTODY" | "RELEASED";
  notes?: string | null;
  status: ReportStatus;
  is_escalated: boolean;
  version: number;
  created_at: string;
}

export interface PublicFoundTipItem {
  id: string;
  event_id: string;
  tip_ref: string;
  observed_zone: string;
  observed_at: string;
  description: string;
  safe_location_note?: string | null;
  triage_status: "NEW" | "REVIEWED" | "CONVERTED" | "DISMISSED";
  converted_found_report_id?: string | null;
  created_at: string;
}

export function listFamilyMissingReports(): Promise<MissingReportItem[]> {
  return apiRequest("/family/missing-reports");
}

export function createFamilyMissingReport(payload: {
  member_id: string;
  last_seen_zone: string;
  clothing_desc?: string;
  identifying_desc?: string;
  notes?: string;
  client_request_id?: string;
}): Promise<MissingReportItem> {
  return apiRequest("/family/missing-reports", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateFamilyMissingReport(
  reportId: string,
  payload: {
    last_seen_zone?: string;
    last_seen_at?: string;
    clothing_desc?: string;
    identifying_desc?: string;
    notes?: string;
  }
): Promise<MissingReportItem> {
  return apiRequest(`/family/missing-reports/${reportId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function listStaffMissingReports(): Promise<MissingReportItem[]> {
  return apiRequest("/staff/missing-reports");
}

export function updateStaffMissingLocation(
  reportId: string,
  payload: {
    helpdesk_id?: string;
    location_label?: string;
    lat?: number;
    lng?: number;
    notes?: string;
  }
): Promise<MissingReportItem> {
  return apiRequest(`/staff/missing-reports/${reportId}/location`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export interface VerifiedCaseClosePayload {
  verification_mode: "PARENT_QR" | "PARENT_DETAILS";
  parent_qr_token?: string;
  parent_name?: string;
  parent_phone?: string;
  recipient_name?: string;
  recipient_rel?: string;
  helpdesk_id?: string;
  notes?: string;
}

export function closeStaffMissingCase(
  reportId: string,
  payload: VerifiedCaseClosePayload
): Promise<MissingReportItem> {
  return apiRequest(`/staff/missing-reports/${reportId}/close`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listStaffFoundReports(): Promise<FoundReportItem[]> {
  return apiRequest("/staff/found-reports");
}

export function createStaffFoundReport(payload: {
  event_id: string;
  receiving_helpdesk_id: string;
  qr_token_or_ref?: string;
  observed_name?: string;
  approx_age?: number;
  spoken_lang?: string;
  found_zone: string;
  clothing_desc?: string;
  identifying_desc?: string;
  custody_status?: string;
  notes?: string;
  client_request_id?: string;
}): Promise<FoundReportItem> {
  return apiRequest("/staff/found-reports", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function approvePublicDisclosure(
  reportId: string,
  payload: { display_name_approved: boolean; redacted_summary?: string }
): Promise<{ id: string; public_alias: string; is_active: boolean }> {
  return apiRequest(`/staff/missing-reports/${reportId}/disclosure`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function revokePublicDisclosure(reportId: string): Promise<void> {
  return apiRequest(`/staff/missing-reports/${reportId}/disclosure`, {
    method: "DELETE",
  });
}

export function submitPublicFoundTip(payload: {
  observed_zone: string;
  description: string;
  finder_contact_optional?: string;
  safe_location_note?: string;
  qr_token?: string;
  public_disclosure_id?: string;
  missing_report_id?: string;
}): Promise<PublicFoundTipItem> {
  return apiRequest("/public/found-tips", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function reportMatchedMissingLocation(
  reportId: string,
  payload: TagScanLocationPayload
): Promise<TagScanLocationResponse> {
  return apiRequest<TagScanLocationResponse>(`/public/missing/${encodeURIComponent(reportId)}/report-location`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listStaffPublicTips(): Promise<PublicFoundTipItem[]> {
  return apiRequest("/staff/public-tips");
}

export function triagePublicTip(
  tipId: string,
  payload: { action: "REVIEWED" | "DISMISSED" | "CONVERT"; helpdesk_id?: string }
): Promise<{ tip: PublicFoundTipItem; found_report?: FoundReportItem | null }> {
  return apiRequest(`/staff/public-tips/${tipId}/triage`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
