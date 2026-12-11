import Dexie, { Table } from "dexie";

export interface OfflineOutboxItem {
  operation_id: string;
  client_uuid: string;
  device_id: string;
  helpdesk_id: string;
  operation_type:
    | "CREATE_FOUND_REPORT"
    | "UPDATE_FOUND_REPORT"
    | "CREATE_MISSING_REPORT"
    | "ADD_CASE_NOTE";
  entity_type: string;
  entity_id?: string | null;
  base_version?: number | null;
  payload: Record<string, unknown>;
  sync_state: "PENDING" | "APPLIED" | "CONFLICT" | "REJECTED";
  conflict_reason?: string | null;
  server_snapshot?: Record<string, unknown> | null;
  retry_count: number;
  created_at: string;
}

export interface CachedTagRecord {
  printable_ref: string;
  token_hash: string;
  status: string;
  member_name?: string | null;
  approx_age?: number | null;
  event_clothing?: string | null;
}

export interface CachedReportRecord {
  id: string;
  report_ref: string;
  zone: string;
  status: string;
  version: number;
  summary: string;
  updated_at: string;
}

export class SangamOfflineDB extends Dexie {
  outbox!: Table<OfflineOutboxItem, string>;
  cachedTags!: Table<CachedTagRecord, string>;
  cachedFoundReports!: Table<CachedReportRecord, string>;

  constructor() {
    super("SangamStaffOfflineDB");
    this.version(1).stores({
      outbox: "operation_id, sync_state, created_at, helpdesk_id",
      cachedTags: "printable_ref, token_hash",
      cachedFoundReports: "id, report_ref, updated_at",
    });
  }
}

export const offlineDb = new SangamOfflineDB();

export async function purgeOfflineStaffCache(): Promise<void> {
  try {
    await offlineDb.cachedTags.clear();
    await offlineDb.cachedFoundReports.clear();
    await offlineDb.outbox.clear();
  } catch {
    // IndexedDB unavailable in non-browser tests
  }
}
