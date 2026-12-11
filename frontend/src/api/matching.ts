import { apiRequest } from "./client";
import { MissingReportItem } from "./reports";

export interface PublicAlertCandidate {
  public_disclosure_id: string;
  public_alias: string;
  display_name?: string | null;
  approx_age_range?: string | null;
  last_seen_zone: string;
  redacted_summary: string;
  score: number;
  evidence_coverage: number;
  matched_fields: string[];
  explanation: {
    notes?: string[];
    disclaimer?: string;
  };
}

export interface PublicSearchResponse {
  candidates: PublicAlertCandidate[];
  neutral_guidance: string;
}

export interface PublicAiCandidate {
  missing_report_id?: string | null;
  public_disclosure_id?: string | null;
  member_id?: string | null;
  report_ref: string;
  public_alias: string;
  approx_age_range?: string | null;
  last_seen_zone: string;
  clothing_summary?: string | null;
  has_active_missing_report: boolean;
  embedding_similarity?: number | null;
  score: number;
  reason: string;
}

export interface PublicAiSearchResponse {
  model_used: string;
  extracted_summary: string;
  candidates: PublicAiCandidate[];
  neutral_guidance: string;
}

export interface FamilyFoundCandidate {
  found_report_id: string;
  report_ref: string;
  found_zone: string;
  found_at: string;
  helpdesk_name: string;
  approx_age?: number | null;
  clothing_summary?: string | null;
  score: number;
  evidence_coverage: number;
  matched_fields: string[];
  conflicting_fields: string[];
  explanation: Record<string, unknown>;
}

export interface StaffMatchCandidate {
  id: string;
  missing_report_id: string;
  missing_report_ref: string;
  missing_subject_name?: string | null;
  missing_zone: string;
  missing_status: string;
  found_report_id: string;
  found_report_ref: string;
  found_observed_name?: string | null;
  found_zone: string;
  found_status: string;
  found_identity_status: string;
  found_custody_status: string;
  score: number;
  evidence_coverage: number;
  matched_fields: string[];
  conflicting_fields: string[];
  explanation: {
    field_scores?: Record<string, number>;
    notes?: string[];
    requires_manual_review?: boolean;
  };
  status: "SUGGESTED" | "CLAIMED" | "ACCEPTED" | "REJECTED";
  claims: Array<{
    id: string;
    claim_notes?: string | null;
    status: string;
  }>;
}

export interface StaffRegistrationCandidate {
  member_id: string;
  family_id: string;
  family_ref: string;
  full_name: string;
  approx_age?: number | null;
  gender?: string | null;
  preferred_lang: string;
  event_clothing?: string | null;
  active_tag_ref?: string | null;
  score: number;
  matched_fields: string[];
  conflicting_fields: string[];
}

export interface AiMatchCandidate {
  missing_report_id: string;
  report_ref: string;
  subject_name?: string | null;
  approx_age?: number | null;
  gender?: string | null;
  preferred_lang: string;
  clothing_desc?: string | null;
  identifying_desc?: string | null;
  last_seen_zone: string;
  last_found_zone?: string | null;
  status: string;
  qr_tag_ref?: string | null;
  reg_id?: string | null;
  guardian_name?: string | null;
  guardian_phone?: string | null;
  score: number;
  confidence: string;
  reason: string;
  matched_signals: string[];
  conflicts: string[];
}

export interface AiMatchResponse {
  model_used: string;
  extracted_summary: string;
  total_active_reports: number;
  matches: AiMatchCandidate[];
}

export function publicSearchMissing(payload: {
  approx_age?: number;
  gender?: string;
  language?: string;
  found_zone?: string;
  clothing_desc?: string;
  observed_name?: string;
}): Promise<PublicSearchResponse> {
  return apiRequest("/public/missing/search", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function publicAiSearchMissing(payload: {
  approx_age?: number;
  clothing_desc?: string;
  found_zone?: string;
  description?: string;
  top_k?: number;
}): Promise<PublicAiSearchResponse> {
  return apiRequest("/public/missing/ai-search", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function publicFaceScanMissing(payload: {
  image_base64: string;
  image_mime_type?: string;
  found_zone?: string;
  approx_age?: number;
  top_k?: number;
}): Promise<PublicAiSearchResponse> {
  return apiRequest("/public/missing/face-scan", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function previewFamilyFoundMatches(payload: {
  member_id: string;
  last_seen_zone: string;
  clothing_desc?: string;
}): Promise<FamilyFoundCandidate[]> {
  return apiRequest("/family/missing/preview-matches", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function createFamilyMissingWithClaim(payload: {
  member_id: string;
  last_seen_zone: string;
  last_seen_at?: string;
  clothing_desc?: string;
  notes?: string;
  selected_found_report_id?: string;
  claim_notes?: string;
  client_request_id?: string;
}): Promise<{ missing_report: MissingReportItem; claim: unknown }> {
  return apiRequest("/family/missing-reports/with-claim", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function listStaffMatches(status?: string): Promise<StaffMatchCandidate[]> {
  const qs = status ? `?status=${encodeURIComponent(status)}` : "";
  return apiRequest(`/staff/matches${qs}`);
}

export function recomputeStaffMatches(): Promise<{ candidates_evaluated: number }> {
  return apiRequest("/staff/matches/recompute", { method: "POST" });
}

export function searchStaffRegistrations(payload: {
  query_name?: string;
  approx_age?: number;
  clothing_desc?: string;
}): Promise<StaffRegistrationCandidate[]> {
  return apiRequest("/staff/registrations/search", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function aiIdentifyMissingReports(payload: {
  description?: string;
  approx_age?: number;
  gender?: string;
  zone?: string;
  image_base64?: string;
  image_mime_type?: string;
  top_k?: number;
}): Promise<AiMatchResponse> {
  return apiRequest("/staff/matches/ai-identify", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
