import { apiRequest } from "./client";

export interface NotificationItem {
  id: string;
  category: string;
  priority: "LOW" | "NORMAL" | "HIGH" | "CRITICAL";
  title_key: string;
  body_params: Record<string, string>;
  case_ref?: string | null;
  is_read: boolean;
  channel: string;
  delivery_status: string;
  created_at: string;
}

export interface NotificationListResponse {
  unread_count: number;
  items: NotificationItem[];
}

export interface AnalyticsSummary {
  total_families: number;
  total_registered_members: number;
  tag_counts: Record<string, number>;
  active_unmatched_missing_reports: number;
  active_unmatched_found_reports: number;
  pending_match_candidates: number;
  pending_parent_claims: number;
  verification_queue_cases: number;
  reunited_cases: number;
  escalated_cases: number;
  pending_sync_conflicts: number;
  avg_minutes_to_initial_match?: number | null;
  avg_minutes_to_verified_reunion?: number | null;
  desk_activity: Array<{
    helpdesk_id: string;
    code: string;
    name: string;
    zone: string;
    operating_status: string;
    found_reports_count: number;
    active_cases_count: number;
    reunited_cases_count: number;
  }>;
}

export function fetchNotifications(): Promise<NotificationListResponse> {
  return apiRequest("/notifications");
}

export function markNotificationRead(id: string): Promise<NotificationItem> {
  return apiRequest(`/notifications/${id}/read`, { method: "POST" });
}

export function markAllNotificationsRead(): Promise<{ status: string }> {
  return apiRequest("/notifications/read-all", { method: "POST" });
}

export function fetchAnalyticsSummary(helpdeskId?: string): Promise<AnalyticsSummary> {
  const qs = helpdeskId ? `?helpdesk_id=${encodeURIComponent(helpdeskId)}` : "";
  return apiRequest(`/admin/analytics/summary${qs}`);
}
