import { apiRequest } from "../api/client";
import { CachedTagRecord, offlineDb, OfflineOutboxItem } from "./db";

function getDeviceId(): string {
  const key = "sangam_device_id";
  let val = localStorage.getItem(key);
  if (!val) {
    val = `web-${crypto.randomUUID().slice(0, 8)}`;
    localStorage.setItem(key, val);
  }
  return val;
}

export async function queueOfflineFoundReport(input: {
  helpdesk_id: string;
  event_id: string;
  found_zone: string;
  observed_name?: string;
  approx_age?: number;
  clothing_desc?: string;
  notes?: string;
}): Promise<OfflineOutboxItem> {
  const item: OfflineOutboxItem = {
    operation_id: crypto.randomUUID(),
    client_uuid: crypto.randomUUID(),
    device_id: getDeviceId(),
    helpdesk_id: input.helpdesk_id,
    operation_type: "CREATE_FOUND_REPORT",
    entity_type: "found_report",
    payload: {
      event_id: input.event_id,
      found_zone: input.found_zone,
      observed_name: input.observed_name || null,
      approx_age: input.approx_age ?? null,
      clothing_desc: input.clothing_desc || null,
      notes: input.notes || null,
    },
    sync_state: "PENDING",
    retry_count: 0,
    created_at: new Date().toISOString(),
  };
  await offlineDb.outbox.put(item);
  return item;
}

export async function syncOutboxAndPull(): Promise<{
  applied: number;
  conflicts: number;
  rejected: number;
}> {
  const pending = await offlineDb.outbox
    .where("sync_state")
    .equals("PENDING")
    .sortBy("created_at");

  let applied = 0;
  let conflicts = 0;
  let rejected = 0;

  if (pending.length > 0) {
    const pushRes = await apiRequest<{
      results: Array<{
        operation_id: string;
        sync_state: "APPLIED" | "CONFLICT" | "REJECTED";
        conflict_reason?: string | null;
        server_snapshot?: Record<string, unknown> | null;
      }>;
      applied_count: number;
      conflict_count: number;
      rejected_count: number;
    }>("/sync/push", {
      method: "POST",
      body: JSON.stringify({
        operations: pending.map((op) => ({
          operation_id: op.operation_id,
          client_uuid: op.client_uuid,
          device_id: op.device_id,
          helpdesk_id: op.helpdesk_id,
          operation_type: op.operation_type,
          entity_type: op.entity_type,
          entity_id: op.entity_id ?? null,
          base_version: op.base_version ?? null,
          payload: op.payload,
          created_at: op.created_at,
        })),
      }),
    });

    for (const r of pushRes.results) {
      await offlineDb.outbox.update(r.operation_id, {
        sync_state: r.sync_state,
        conflict_reason: r.conflict_reason ?? null,
        server_snapshot: r.server_snapshot ?? null,
      });
    }
    applied = pushRes.applied_count;
    conflicts = pushRes.conflict_count;
    rejected = pushRes.rejected_count;
  }

  const pullRes = await apiRequest<{
    found_reports: Array<{
      id: string;
      report_ref: string;
      found_zone: string;
      status: string;
      version: number;
      clothing_desc?: string | null;
      updated_at: string;
    }>;
    cached_tags: CachedTagRecord[];
  }>("/sync/pull");

  await offlineDb.cachedTags.clear();
  if (pullRes.cached_tags.length > 0) {
    await offlineDb.cachedTags.bulkPut(pullRes.cached_tags);
  }
  await offlineDb.cachedFoundReports.clear();
  if (pullRes.found_reports.length > 0) {
    await offlineDb.cachedFoundReports.bulkPut(
      pullRes.found_reports.map((f) => ({
        id: f.id,
        report_ref: f.report_ref,
        zone: f.found_zone,
        status: f.status,
        version: f.version,
        summary: f.clothing_desc || "No clothing noted",
        updated_at: f.updated_at,
      }))
    );
  }

  return { applied, conflicts, rejected };
}

export async function lookupOfflineCachedTag(
  printableRef: string
): Promise<CachedTagRecord | undefined> {
  return offlineDb.cachedTags.get(printableRef.trim().toUpperCase());
}

export interface ServerSyncConflict {
  id: string;
  operation_id: string;
  operation_type: string;
  entity_type: string;
  entity_id?: string | null;
  sync_state: string;
  conflict_reason?: string | null;
  server_snapshot?: Record<string, unknown> | null;
}

export function fetchServerSyncConflicts(): Promise<ServerSyncConflict[]> {
  return apiRequest("/sync/conflicts");
}

export function resolveServerSyncConflict(
  syncOpId: string,
  resolution: "KEEP_SERVER" | "APPLY_CLIENT_OVERRIDE"
): Promise<ServerSyncConflict> {
  return apiRequest(`/sync/conflicts/${syncOpId}/resolve`, {
    method: "POST",
    body: JSON.stringify({ resolution }),
  });
}
