import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { fetchPublicHelpdesks } from "../api/client";
import { fetchStaffQrInventorySummary } from "../api/qrFamily";
import { useAuth } from "../features/auth/AuthContext";
import { CachedTagRecord, offlineDb, OfflineOutboxItem } from "../offline/db";
import {
  fetchServerSyncConflicts,
  lookupOfflineCachedTag,
  queueOfflineFoundReport,
  resolveServerSyncConflict,
  syncOutboxAndPull,
} from "../offline/syncService";

function padTwo(n: number): string {
  return String(n).padStart(2, "0");
}

export function StaffSyncPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [isOnline, setIsOnline] = useState(
    typeof navigator !== "undefined" ? navigator.onLine : true
  );
  const [outboxItems, setOutboxItems] = useState<OfflineOutboxItem[]>([]);
  const [syncMsg, setSyncMsg] = useState<string | null>(null);

  const inventoryQuery = useQuery({
    queryKey: ["staff-qr-summary"],
    queryFn: fetchStaffQrInventorySummary,
    enabled: isOnline,
  });
  const helpdesksQuery = useQuery({
    queryKey: ["public-helpdesks"],
    queryFn: () => fetchPublicHelpdesks(),
    enabled: isOnline,
  });

  const defaultDesk = user?.helpdesks[0]?.helpdesk_id || "";
  const [helpdeskId, setHelpdeskId] = useState(defaultDesk);
  const [eventId, setEventId] = useState("");
  const [foundZone, setFoundZone] = useState("");
  const [observedName, setObservedName] = useState("");
  const [approxAge, setApproxAge] = useState("");
  const [clothing, setClothing] = useState("");

  const [tagRefQuery, setTagRefQuery] = useState("");
  const [cachedTagMatch, setCachedTagMatch] = useState<CachedTagRecord | null | undefined>(
    undefined
  );

  useEffect(() => {
    if (!eventId && inventoryQuery.data?.event_id) {
      setEventId(inventoryQuery.data.event_id);
    }
  }, [eventId, inventoryQuery.data?.event_id]);

  useEffect(() => {
    if (!helpdeskId && (defaultDesk || helpdesksQuery.data?.[0]?.id)) {
      setHelpdeskId(defaultDesk || helpdesksQuery.data?.[0]?.id || "");
    }
  }, [helpdeskId, defaultDesk, helpdesksQuery.data]);

  const loadOutbox = async () => {
    const items = await offlineDb.outbox.orderBy("created_at").reverse().toArray();
    setOutboxItems(items);
  };

  useEffect(() => {
    void loadOutbox();
    const onOnline = () => setIsOnline(true);
    const onOffline = () => setIsOnline(false);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, []);

  const conflictsQuery = useQuery({
    queryKey: ["sync-conflicts"],
    queryFn: fetchServerSyncConflicts,
    enabled: isOnline,
  });

  const syncMut = useMutation({
    mutationFn: syncOutboxAndPull,
    onSuccess: async (res) => {
      await loadOutbox();
      queryClient.invalidateQueries({ queryKey: ["sync-conflicts"] });
      queryClient.invalidateQueries({ queryKey: ["staff-found-reports"] });
      setSyncMsg(
        `Sync complete: ${res.applied} applied, ${res.conflicts} conflicts, ${res.rejected} rejected.`
      );
    },
    onError: () =>
      setSyncMsg("Sync failed — queued items remain safely in local IndexedDB outbox."),
  });

  const resolveMut = useMutation({
    mutationFn: ({
      id,
      resolution,
    }: {
      id: string;
      resolution: "KEEP_SERVER" | "APPLY_CLIENT_OVERRIDE";
    }) => resolveServerSyncConflict(id, resolution),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["sync-conflicts"] }),
  });

  const handleOfflineQueue = async (e: React.FormEvent) => {
    e.preventDefault();
    await queueOfflineFoundReport({
      helpdesk_id: helpdeskId || defaultDesk,
      event_id: eventId,
      found_zone: foundZone,
      observed_name: observedName || undefined,
      approx_age: approxAge ? Number(approxAge) : undefined,
      clothing_desc: clothing || undefined,
    });
    setFoundZone("");
    setObservedName("");
    setApproxAge("");
    setClothing("");
    setSyncMsg("Saved locally to IndexedDB outbox (PENDING). Ready to sync when connected.");
    await loadOutbox();
  };

  const handleCachedLookup = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await lookupOfflineCachedTag(tagRefQuery);
    setCachedTagMatch(res ?? null);
  };

  const pendingCount = outboxItems.filter((i) => i.sync_state === "PENDING").length;
  const syncedCount = outboxItems.filter((i) => i.sync_state === "APPLIED").length;
  const serverConflicts = conflictsQuery.data ?? [];
  const localConflicts = outboxItems.filter((i) => i.sync_state === "CONFLICT").length;
  const needsReviewCount = serverConflicts.length || localConflicts;

  const inputClass =
    "w-full h-10 px-3.5 bg-white border border-[#D3DBD7] rounded-[10px] text-[13px] text-[#132F3B] placeholder:text-[#8E9E99]";

  return (
    <div className="space-y-6">
      {/* Screen 24 · Offline queue and conflicts */}
      <div>
        <h1 className="font-heading text-[28px] leading-[1.2] font-bold text-[#132F3B]">
          Saved here. Waiting to sync.
        </h1>
        <p className="text-[14px] text-[#52646B] mt-1">
          {pendingCount} pending actions on this trusted device · {isOnline ? "Connection active" : "Offline mode"}
        </p>
      </div>

      <div className="bg-[#FFF1D9] text-[#5C4110] rounded-[12px] px-4 py-3 text-[13px]">
        Connection unavailable or intermittent? New records can be saved locally. Updates from other desks and final handover approval require a connection.
      </div>

      {syncMsg && (
        <div className="bg-[#D9EEE5] text-[#087F70] text-[13px] font-medium rounded-[12px] px-4 py-3">
          {syncMsg}
        </div>
      )}

      {/* 3 Status KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-1.5">
          <div className="text-[13px] text-[#52646B]">Pending</div>
          <div className="font-heading text-[32px] font-bold text-[#132F3B] tabular-nums">
            {padTwo(pendingCount)}
          </div>
          <div className="text-[12px] text-[#52646B]">Ready to retry</div>
        </div>

        <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-1.5">
          <div className="text-[13px] text-[#52646B]">Needs review</div>
          <div className="font-heading text-[32px] font-bold text-[#132F3B] tabular-nums">
            {padTwo(needsReviewCount)}
          </div>
          <div className="text-[12px] text-[#52646B]">Server record changed</div>
        </div>

        <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-1.5">
          <div className="text-[13px] text-[#52646B]">Synced</div>
          <div className="font-heading text-[32px] font-bold text-[#132F3B] tabular-nums">
            {padTwo(syncedCount)}
          </div>
          <div className="text-[12px] text-[#52646B]">Server acknowledged</div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 items-start">
        <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-4">
          <h2 className="font-heading text-[20px] font-bold text-[#132F3B]">Outbox</h2>

          {outboxItems.length === 0 ? (
            <p className="text-[14px] text-[#52646B]">
              No pending operations in local IndexedDB outbox.
            </p>
          ) : (
            <ul className="space-y-2 text-[14px] text-[#4B5E65]">
              {outboxItems.slice(0, 6).map((op) => (
                <li key={op.operation_id} className="flex items-center justify-between gap-2">
                  <span>
                    <strong className="text-[#132F3B] font-mono text-[12px]">
                      {op.operation_type}
                    </strong>{" "}
                    · {String(op.payload.found_zone || op.entity_type)}
                  </span>
                  <span className="text-[12px] font-semibold text-[#087F70]">{op.sync_state}</span>
                </li>
              ))}
            </ul>
          )}

          <button
            type="button"
            disabled={!isOnline || syncMut.isPending}
            onClick={() => syncMut.mutate()}
            className="w-full h-11 rounded-[12px] border border-[#D3DBD7] bg-white hover:bg-[#F7F8F4] disabled:opacity-50 text-[14px] font-semibold text-[#132F3B] transition"
          >
            {syncMut.isPending ? "Syncing..." : isOnline ? "Sync outbox now" : "Retry when connected"}
          </button>

          <p className="text-[12px] text-[#52646B]">
            Each action keeps a unique ID. Retrying must not create another report.
          </p>
        </div>

        <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-4">
          <span className="inline-block bg-[#FCEBE7] text-[#A33327] text-[11px] font-bold tracking-[0.05em] uppercase px-3 py-1 rounded-lg">
            REVIEW NEEDED
          </span>

          {serverConflicts.length === 0 ? (
            <>
              <h2 className="font-heading text-[20px] font-bold text-[#132F3B]">
                No unresolved server conflicts
              </h2>
              <p className="text-[14px] text-[#52646B]">
                If another desk closes or updates a case while this device is offline, conflicts appear here for manual review.
              </p>
              <div className="bg-[#FFF1D9] text-[#5C4110] rounded-[12px] p-3 text-[13px]">
                Do not reopen or overwrite a closed case automatically.
              </div>
              <Link
                to="/staff/cases"
                className="inline-flex items-center justify-center w-full h-11 rounded-[12px] bg-[#087F70] hover:bg-[#06695C] text-white text-[14px] font-semibold transition"
              >
                Review latest cases
              </Link>
            </>
          ) : (
            <div className="space-y-3">
              <h2 className="font-heading text-[20px] font-bold text-[#132F3B]">
                Server record changed elsewhere
              </h2>
              {serverConflicts.map((c) => (
                <div key={c.id} className="border border-[#FCEBE7] bg-[#FCEBE7]/30 rounded-[12px] p-3.5 space-y-2.5 text-[13px]">
                  <div className="font-semibold text-[#A33327]">{c.conflict_reason}</div>
                  <div className="bg-[#FFF1D9] text-[#5C4110] rounded-[10px] p-2.5 text-[12px]">
                    Do not reopen or overwrite a closed case automatically.
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => resolveMut.mutate({ id: c.id, resolution: "KEEP_SERVER" })}
                      className="flex-1 h-10 rounded-[10px] bg-[#087F70] text-white text-[13px] font-semibold"
                    >
                      Keep server version
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        resolveMut.mutate({ id: c.id, resolution: "APPLY_CLIENT_OVERRIDE" })
                      }
                      className="flex-1 h-10 rounded-[10px] border border-[#D3DBD7] bg-white text-[#A33327] text-[13px] font-semibold"
                    >
                      Override offline edit
                    </button>
                  </div>
                </div>
              ))}
              <Link
                to="/staff/cases"
                className="inline-flex items-center justify-center w-full h-11 rounded-[12px] bg-[#087F70] text-white text-[14px] font-semibold"
              >
                Review latest case
              </Link>
            </div>
          )}
        </div>
      </div>

      {/* Offline Intake & Provisional Cache Lookup */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-3">
          <h2 className="font-heading text-[18px] font-bold text-[#132F3B]">
            Queue found report (works offline)
          </h2>
          <form onSubmit={handleOfflineQueue} className="space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <input
                type="text"
                required
                value={foundZone}
                onChange={(e) => setFoundZone(e.target.value)}
                placeholder="Found zone (e.g. Gate 2)"
                className={inputClass}
              />
              <input
                type="text"
                value={observedName}
                onChange={(e) => setObservedName(e.target.value)}
                placeholder="Observed name (optional)"
                className={inputClass}
              />
              <input
                type="number"
                value={approxAge}
                onChange={(e) => setApproxAge(e.target.value)}
                placeholder="Approx age"
                className={inputClass}
              />
              <input
                type="text"
                value={clothing}
                onChange={(e) => setClothing(e.target.value)}
                placeholder="Clothing description"
                className={inputClass}
              />
            </div>
            <button
              type="submit"
              className="px-5 h-10 rounded-[10px] bg-[#087F70] text-white text-[13px] font-semibold"
            >
              Save to offline outbox
            </button>
          </form>
        </div>

        <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-3">
          <h2 className="font-heading text-[18px] font-bold text-[#132F3B]">
            Offline cached wristband lookup (provisional)
          </h2>
          <form onSubmit={handleCachedLookup} className="flex gap-2">
            <input
              type="text"
              required
              value={tagRefQuery}
              onChange={(e) => setTagRefQuery(e.target.value)}
              placeholder="Printable ref (e.g. IND-001)"
              className={`${inputClass} uppercase`}
            />
            <button
              type="submit"
              className="px-4 h-10 rounded-[10px] bg-[#132F3B] text-white text-[13px] font-semibold shrink-0"
            >
              Lookup
            </button>
          </form>
          {cachedTagMatch && (
            <div className="bg-[#FFF1D9] text-[#5C4110] rounded-[10px] p-3 text-[13px] space-y-1">
              <div className="font-bold">
                Provisional offline match — verify online before handover
              </div>
              <div>
                <strong>{cachedTagMatch.member_name || "Unknown"}</strong> · Age:{" "}
                {cachedTagMatch.approx_age ?? "?"} · {cachedTagMatch.event_clothing}
              </div>
            </div>
          )}
          {cachedTagMatch === null && (
            <p className="text-[13px] text-[#52646B]">
              Tag not found in local cache. Connect to sync or record an offline found report.
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
