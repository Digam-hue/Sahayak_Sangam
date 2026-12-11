import { apiRequest } from "./client";

export type TagStatus = "UNASSIGNED" | "ASSIGNED" | "REVOKED" | "LOST";

export interface MemberItem {
  id: string;
  family_id: string;
  full_name: string;
  approx_age?: number | null;
  age_band?: string | null;
  gender?: string | null;
  preferred_lang: string;
  relationship_to_guardian: string;
  identifying_desc?: string | null;
  event_clothing?: string | null;
  has_photo?: boolean;
  photo_base64?: string | null;
  medical_alert_flag: boolean;
  version: number;
  active_tag_id?: string | null;
  active_tag_ref?: string | null;
  active_tag_status?: TagStatus | null;
}

export interface EmergencyContactItem {
  id: string;
  name: string;
  phone_e164: string;
  relationship_label: string;
  priority: number;
  notes?: string | null;
}

export interface FamilyGuardianItem {
  id: string;
  user_id: string;
  full_name: string;
  phone_e164?: string | null;
  guardian_role: "PRIMARY" | "CO_GUARDIAN";
  relationship_label?: string | null;
  is_verified: boolean;
  can_manage: boolean;
}

export interface FamilyItem {
  id: string;
  event_id: string;
  family_ref: string;
  primary_phone_e164: string;
  preferred_lang: string;
  version: number;
  members: MemberItem[];
  emergency_contacts: EmergencyContactItem[];
  guardians: FamilyGuardianItem[];
}

export interface PublicTagScanResponse {
  viewer_scope: "UNAVAILABLE" | "UNASSIGNED" | "PUBLIC" | "OWN_FAMILY" | "STAFF";
  tag_status?: TagStatus | null;
  printable_ref?: string | null;
  pack_code?: string | null;
  reg_id?: string | null;
  pilgrim_status?: "MISSED" | "SAFE" | null;
  pilgrim_name?: string | null;
  guardian_name?: string | null;
  guardian_phone?: string | null;
  guidance_message: string;
  approved_missing_summary?: Record<string, unknown> | null;
  active_missing_report?: Record<string, unknown> | null;
  member?: MemberItem | null;
  family_ref?: string | null;
  emergency_contacts: EmergencyContactItem[];
}

export interface MissedPilgrimDetails {
  printable_ref?: string | null;
  reg_id?: string | null;
  report_ref: string;
  status: string;
  full_name: string;
  approx_age?: number | null;
  preferred_lang?: string | null;
  clothing_desc?: string | null;
  identifying_desc?: string | null;
  last_seen_zone?: string | null;
  last_seen_at?: string | null;
  notes?: string | null;
  last_found_zone?: string | null;
  last_found_lat?: number | null;
  last_found_lng?: number | null;
  last_found_at?: string | null;
  guardian_name?: string | null;
  guardian_phone?: string | null;
  emergency_contacts?: EmergencyContactItem[];
}

export interface TagScanLocationPayload {
  lat?: number | null;
  lng?: number | null;
  location_label?: string | null;
  scanner_note?: string | null;
}

export interface TagScanLocationResponse {
  report_ref: string;
  status: string;
  last_found_zone: string;
  last_found_lat?: number | null;
  last_found_lng?: number | null;
  last_found_at: string;
}

export interface QrBatchSummary {
  id: string;
  event_id: string;
  batch_code: string;
  tag_count: number;
  pack_size: number;
  created_at: string;
}

export interface QrBatchGenerated extends QrBatchSummary {
  packs: Array<{
    id: string;
    pack_code: string;
    activation_code: string;
    max_claims: number;
    pack_status: string;
    tags: Array<{
      id: string;
      printable_ref: string;
      raw_token: string;
      qr_url: string;
      status: TagStatus;
    }>;
  }>;
}

export function scanPublicTag(token: string): Promise<PublicTagScanResponse> {
  return apiRequest<PublicTagScanResponse>(`/public/tags/${encodeURIComponent(token)}`);
}

export function getMissedPilgrimDetails(token: string): Promise<MissedPilgrimDetails> {
  return apiRequest<MissedPilgrimDetails>(`/public/tags/${encodeURIComponent(token)}/missed-details`);
}

export function reportMissedTagLocation(
  token: string,
  payload: TagScanLocationPayload,
): Promise<TagScanLocationResponse> {
  return apiRequest<TagScanLocationResponse>(`/public/tags/${encodeURIComponent(token)}/report-location`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function generateMissingReportFromQr(
  token: string,
  payload: {
    lat?: number | null;
    lng?: number | null;
    location_label?: string | null;
    clothing_desc?: string | null;
    notes?: string | null;
  },
): Promise<{
  id: string;
  report_ref: string;
  status: string;
  last_seen_zone: string;
  last_found_zone?: string | null;
}> {
  return apiRequest(`/public/tags/${encodeURIComponent(token)}/report-missing`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function staffLookupTag(refOrToken: string): Promise<PublicTagScanResponse> {
  return apiRequest<PublicTagScanResponse>(
    `/staff/tags/lookup?ref_or_token=${encodeURIComponent(refOrToken)}`
  );
}

export function fetchMyFamilies(): Promise<FamilyItem[]> {
  return apiRequest<FamilyItem[]>("/families/me");
}

export function claimQrTag(payload: {
  token?: string;
  printable_ref?: string;
  activation_code?: string;
  family_id?: string;
  preferred_lang: string;
  consent_accepted: boolean;
  member: {
    full_name: string;
    approx_age?: number;
    gender?: string;
    preferred_lang: string;
    relationship_to_guardian: string;
    identifying_desc?: string;
    event_clothing?: string;
    photo_base64?: string;
    medical_alert_flag?: boolean;
  };
  emergency_contact?: {
    name: string;
    phone: string;
    relationship_label: string;
  };
}): Promise<{ family: FamilyItem; member: MemberItem; tag_ref: string; pack_code: string }> {
  return apiRequest("/tags/claim", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function replaceQrTag(payload: {
  member_id: string;
  new_token?: string;
  new_printable_ref?: string;
  activation_code?: string;
  reason?: string;
}): Promise<MemberItem> {
  return apiRequest("/tags/replace", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function addEmergencyContact(
  familyId: string,
  payload: { name: string; phone: string; relationship_label: string; priority?: number }
): Promise<EmergencyContactItem> {
  return apiRequest(`/families/me/${familyId}/contacts`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function deleteEmergencyContact(familyId: string, contactId: string): Promise<void> {
  return apiRequest(`/families/me/${familyId}/contacts/${contactId}`, {
    method: "DELETE",
  });
}

export function addCoGuardian(
  familyId: string,
  payload: { phone: string; full_name: string; relationship_label: string; can_manage: boolean }
): Promise<FamilyGuardianItem> {
  return apiRequest(`/families/me/${familyId}/guardians`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export interface StaffQrInventorySummary {
  event_id?: string | null;
  event_name: string;
  counts: {
    UNASSIGNED: number;
    ASSIGNED: number;
    REVOKED: number;
    LOST: number;
  };
  latest_batch?: {
    id: string;
    batch_code: string;
    tag_count: number;
    pack_size: number;
    created_at: string;
  } | null;
  tags: Array<{
    id: string;
    printable_ref: string;
    status: TagStatus;
    member_id?: string | null;
    member_name?: string | null;
    family_ref?: string | null;
    updated_at: string;
  }>;
}

export function fetchStaffQrInventorySummary(): Promise<StaffQrInventorySummary> {
  return apiRequest("/staff/qr-inventory/summary");
}

export function listQrBatches(): Promise<QrBatchSummary[]> {
  return apiRequest("/admin/qr-batches");
}

export function createQrBatch(payload: {
  event_id: string;
  batch_code: string;
  pack_count: number;
  pack_size: number;
  base_url: string;
}): Promise<QrBatchGenerated> {
  return apiRequest("/admin/qr-batches", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function reportTagLost(payload: {
  member_id?: string;
  tag_id?: string;
  reason?: string;
}): Promise<{ id: string; printable_ref: string; status: TagStatus }> {
  return apiRequest("/tags/report-lost", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateFamilyMember(
  memberId: string,
  payload: {
    full_name?: string;
    approx_age?: number;
    preferred_lang?: string;
    relationship_to_guardian?: string;
    identifying_desc?: string;
    event_clothing?: string;
    photo_base64?: string;
  }
): Promise<MemberItem> {
  return apiRequest(`/families/me/members/${memberId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function staffAssistedRegistration(payload: {
  family_id?: string;
  guardian_phone: string;
  guardian_name: string;
  preferred_lang: string;
  printable_ref?: string;
  token?: string;
  consent_accepted: boolean;
  member: {
    full_name: string;
    approx_age?: number;
    gender?: string;
    preferred_lang: string;
    relationship_to_guardian: string;
    identifying_desc?: string;
    event_clothing?: string;
    photo_base64?: string;
  };
}): Promise<{ family: FamilyItem; member: MemberItem; tag_ref: string; pack_code: string }> {
  return apiRequest("/staff/registrations", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
