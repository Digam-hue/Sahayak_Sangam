# Offline-First Helpdesk Operation & Sync

## Architecture
Provisioned staff browsers run as an installable PWA (`vite-plugin-pwa`) backed by **Dexie (IndexedDB)** (`SangamStaffOfflineDB`):
- **Outbox (`outbox` table)**: Stores queued mutations (`CREATE_FOUND_REPORT`, `UPDATE_FOUND_REPORT`, `CREATE_MISSING_REPORT`, `ADD_CASE_NOTE`) with client-generated UUID `operation_id`, `client_uuid`, `device_id`, `helpdesk_id`, `base_version`, `payload`, and `sync_state`.
- **Minimal Staff Cache**: Stores only desk-scoped `cachedFoundReports` and `cachedTags` (printable ref + member summary) for offline lookup. Workbox explicitly applies `NetworkOnly` to `/api/v1/auth/`, `/api/v1/public/missing/`, and `/api/v1/families/` so sensitive endpoints are never cached by the Service Worker.
- **Logout Purge**: `logout()` invokes `purgeOfflineStaffCache()` to wipe IndexedDB caches on sign-out.

## Sync Protocol & Conflict Handling
1. On reconnect or manual **Sync Now**, client sends ordered operations to `POST /api/v1/sync/push`.
2. Backend revalidates live JWT/session and active `staff_assignments` (never trusting client-claimed roles or helpdesk IDs).
3. **Idempotency**: Duplicate `operation_id` submissions return the recorded outcome without duplicating database rows.
4. **Optimistic Concurrency**: `UPDATE_FOUND_REPORT` checks `base_version == found_reports.version`. If stale, the server refuses to overwrite newer records, stores `CONFLICT` with `server_snapshot`, writes `SYNC_VERSION_CONFLICT` to `audit_logs`, and surfaces explicit `KEEP_SERVER` vs `APPLY_CLIENT_OVERRIDE` resolution in `/staff/sync`.
5. **Post-Sync Matching**: Every applied report triggers the matching engine and broadcasts real-time updates to connected desks.

## Known Operational Limitations
- First-time public visits, new phone OTP login, unknown QR lookup, and cross-desk synchronization require network connectivity.
- Offline matches/lookups are marked **provisional** and cannot authorize final physical handover.
