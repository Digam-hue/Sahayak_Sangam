import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Eye, EyeOff } from "lucide-react";
import { ApiClientError, fetchPublicHelpdesks } from "../api/client";
import { fetchStaffQrInventorySummary } from "../api/qrFamily";
import {
  approvePublicDisclosure,
  createStaffFoundReport,
  listStaffFoundReports,
  listStaffMissingReports,
  listStaffPublicTips,
  revokePublicDisclosure,
  triagePublicTip,
} from "../api/reports";
import { QrScannerInput } from "../components/QrScannerInput";
import { useAuth } from "../features/auth/AuthContext";

function generateRequestId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(36).slice(2, 11)}`;
}

function parseApproxAge(raw: string): number | undefined {
  const nums = raw.match(/\d+/g);
  if (!nums || nums.length === 0) return undefined;
  if (nums.length === 1) return Number(nums[0]);
  return Math.round((Number(nums[0]) + Number(nums[1])) / 2);
}

export function StaffReportsPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();

  const missingQuery = useQuery({
    queryKey: ["staff-missing-reports"],
    queryFn: listStaffMissingReports,
    refetchInterval: 10000,
  });
  const foundQuery = useQuery({
    queryKey: ["staff-found-reports"],
    queryFn: listStaffFoundReports,
    refetchInterval: 10000,
  });
  const tipsQuery = useQuery({
    queryKey: ["staff-public-tips"],
    queryFn: listStaffPublicTips,
    refetchInterval: 10000,
  });
  const inventoryQuery = useQuery({
    queryKey: ["staff-qr-summary"],
    queryFn: fetchStaffQrInventorySummary,
    refetchInterval: 10000,
  });
  const helpdesksQuery = useQuery({
    queryKey: ["public-helpdesks"],
    queryFn: () => fetchPublicHelpdesks(),
  });

  const defaultDeskId = user?.helpdesks[0]?.helpdesk_id || "";
  const [deskId, setDeskId] = useState(defaultDeskId);
  const [eventId, setEventId] = useState("");
  const [qrOrRef, setQrOrRef] = useState("");
  const [showQrScanner, setShowQrScanner] = useState(false);
  const [observedName, setObservedName] = useState("");
  const [approxAge, setApproxAge] = useState("");
  const [foundZone, setFoundZone] = useState("");
  const [foundTimeNote, setFoundTimeNote] = useState("Today, 10:38 AM");
  const [clothing, setClothing] = useState("");
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!eventId && inventoryQuery.data?.event_id) {
      setEventId(inventoryQuery.data.event_id);
    }
  }, [eventId, inventoryQuery.data?.event_id]);

  useEffect(() => {
    if (!deskId && helpdesksQuery.data?.[0]?.id) {
      setDeskId(defaultDeskId || helpdesksQuery.data[0].id);
    }
  }, [deskId, defaultDeskId, helpdesksQuery.data]);

  const activeDeskName =
    user?.helpdesks[0]?.name ||
    helpdesksQuery.data?.find((d) => d.id === deskId)?.name ||
    "Helpdesk";

  const createFoundMutation = useMutation({
    mutationFn: createStaffFoundReport,
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ["staff-found-reports"] });
      setQrOrRef("");
      setShowQrScanner(false);
      setObservedName("");
      setApproxAge("");
      setFoundZone("");
      setClothing("");
      setErrMsg(null);
      setSavedMsg(`Found record ${created.report_ref} saved at ${activeDeskName}.`);
    },
    onError: (err) => {
      setSavedMsg(null);
      setErrMsg(err instanceof ApiClientError ? err.message : "Failed to save found report");
    },
  });

  const disclosureMutation = useMutation({
    mutationFn: async ({ id, enable }: { id: string; enable: boolean }) => {
      if (enable) {
        await approvePublicDisclosure(id, { display_name_approved: false });
      } else {
        await revokePublicDisclosure(id);
      }
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["staff-missing-reports"] }),
  });

  const triageMutation = useMutation({
    mutationFn: ({ tipId, action }: { tipId: string; action: "DISMISSED" | "CONVERT" }) =>
      triagePublicTip(tipId, { action, helpdesk_id: deskId || defaultDeskId }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["staff-public-tips"] });
      queryClient.invalidateQueries({ queryKey: ["staff-found-reports"] });
    },
  });

  const canApproveDisclosure =
    user?.role === "OFFICER" || user?.role === "HELPDESK_MANAGER" || user?.role === "SUPER_ADMIN";

  const inputClass =
    "w-full h-11 px-3.5 bg-white border border-[#D3DBD7] rounded-[10px] text-[14px] text-[#132F3B] placeholder:text-[#8E9E99]";

  return (
    <div className="space-y-6">
      {/* Screen 18 · Found-person intake */}
      <div>
        <h1 className="font-heading text-[28px] leading-[1.2] font-bold text-[#132F3B]">
          Create a found-person record
        </h1>
        <p className="text-[14px] text-[#52646B] mt-1">
          Start here even when there is no wristband, name or missing report.
        </p>
      </div>

      {errMsg && (
        <div role="alert" className="bg-[#FCEBE7] text-[#A33327] text-sm rounded-[12px] p-3.5">
          {errMsg}
        </div>
      )}
      {savedMsg && (
        <div className="bg-[#D9EEE5] text-[#087F70] text-sm font-medium rounded-[12px] p-3.5">
          {savedMsg}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 items-start">
        <div className="lg:col-span-2 bg-white border border-[#DDE3DF] rounded-[16px] p-6 space-y-4">
          <span className="inline-block bg-[#D9EEE5] text-[#087F70] text-[11px] font-bold tracking-[0.06em] uppercase px-3 py-1 rounded-lg">
            FOUND FIRST
          </span>

          {showQrScanner && (
            <div className="p-4 rounded-[12px] bg-[#F7F8F4] border border-[#DDE3DF] space-y-2">
              <div className="flex items-center justify-between text-[13px] font-semibold text-[#132F3B]">
                <span>Scan or enter wristband code</span>
                <button
                  type="button"
                  onClick={() => setShowQrScanner(false)}
                  className="text-[#087F70] text-xs underline"
                >
                  Close
                </button>
              </div>
              <QrScannerInput
                onDetected={(val) => {
                  setQrOrRef(val);
                  setShowQrScanner(false);
                }}
                submitLabel="Attach QR"
              />
            </div>
          )}

          {qrOrRef && (
            <div className="bg-[#D9EEE5] rounded-[10px] px-3.5 py-2 text-[13px] flex items-center justify-between">
              <span>
                Attached wristband: <strong className="font-mono text-[#087F70]">{qrOrRef}</strong>
              </span>
              <button
                type="button"
                onClick={() => setQrOrRef("")}
                className="text-[#087F70] text-xs underline"
              >
                Remove
              </button>
            </div>
          )}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              setErrMsg(null);
              if (!eventId) {
                setErrMsg("Active event ID could not be determined.");
                return;
              }
              if (!deskId) {
                setErrMsg("Please select a receiving helpdesk.");
                return;
              }
              createFoundMutation.mutate({
                event_id: eventId,
                receiving_helpdesk_id: deskId,
                qr_token_or_ref: qrOrRef || undefined,
                observed_name: observedName || undefined,
                approx_age: parseApproxAge(approxAge),
                found_zone: foundZone,
                clothing_desc: clothing || undefined,
                notes: foundTimeNote ? `Found at: ${foundTimeNote}` : undefined,
                client_request_id: generateRequestId(),
              });
            }}
            className="space-y-4"
          >
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-1.5">
                <label className="block text-[13px] font-medium text-[#132F3B]">
                  Name, if known
                </label>
                <input
                  type="text"
                  value={observedName}
                  onChange={(e) => setObservedName(e.target.value)}
                  placeholder="Unknown"
                  className={inputClass}
                />
              </div>

              <div className="space-y-1.5">
                <label className="block text-[13px] font-medium text-[#132F3B]">
                  Approximate age
                </label>
                <input
                  type="text"
                  value={approxAge}
                  onChange={(e) => setApproxAge(e.target.value)}
                  placeholder="60–70 years"
                  className={inputClass}
                />
              </div>

              <div className="space-y-1.5">
                <label className="block text-[13px] font-medium text-[#132F3B]">
                  Found near
                </label>
                <input
                  type="text"
                  required
                  value={foundZone}
                  onChange={(e) => setFoundZone(e.target.value)}
                  placeholder="Gate 2"
                  className={inputClass}
                />
              </div>

              <div className="space-y-1.5">
                <label className="block text-[13px] font-medium text-[#132F3B]">
                  Found at
                </label>
                <input
                  type="text"
                  value={foundTimeNote}
                  onChange={(e) => setFoundTimeNote(e.target.value)}
                  placeholder="Today, 10:38 AM"
                  className={inputClass}
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <label className="block text-[13px] font-medium text-[#132F3B]">
                Clothing and identifying details
              </label>
              <input
                type="text"
                value={clothing}
                onChange={(e) => setClothing(e.target.value)}
                placeholder="Blue sari, glasses · speaks Telugu"
                className={inputClass}
              />
            </div>

            <div className="space-y-1.5">
              <label className="block text-[13px] font-medium text-[#132F3B]">
                Current safe location
              </label>
              <select
                value={deskId}
                onChange={(e) => setDeskId(e.target.value)}
                className={inputClass}
              >
                {user?.helpdesks.map((d) => (
                  <option key={d.helpdesk_id} value={d.helpdesk_id}>
                    {d.name} · {d.zone}
                  </option>
                ))}
                {helpdesksQuery.data
                  ?.filter((d) => !user?.helpdesks.some((uh) => uh.helpdesk_id === d.id))
                  .map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name} · {d.zone}
                    </option>
                  ))}
              </select>
            </div>

            <button
              type="submit"
              disabled={createFoundMutation.isPending}
              className="w-full h-12 rounded-[12px] bg-[#087F70] hover:bg-[#06695C] disabled:opacity-60 text-white text-[15px] font-semibold transition"
            >
              {createFoundMutation.isPending ? "Saving..." : "Save found record"}
            </button>
          </form>
        </div>

        <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-3.5">
          <h2 className="font-heading text-[20px] font-bold text-[#132F3B]">
            Identify with care
          </h2>

          <button
            type="button"
            onClick={() => setShowQrScanner((v) => !v)}
            className="w-full h-11 rounded-[12px] border border-[#D3DBD7] bg-white hover:bg-[#F7F8F4] text-[14px] font-semibold text-[#132F3B] transition"
          >
            Scan a wristband
          </button>

          <p className="text-[13px] leading-[1.48] text-[#52646B]">
            No QR? Search by a description or use an optional consented face capture.
          </p>

          <Link
            to="/staff/matches?flow=consent"
            className="inline-flex items-center justify-center w-full h-11 rounded-[12px] bg-[#087F70] hover:bg-[#06695C] text-white text-[14px] font-semibold transition"
          >
            Review consent &amp; capture face
          </Link>

          <Link
            to="/staff/matches?flow=no-match"
            className="inline-flex items-center justify-center w-full h-11 rounded-[12px] border border-[#D3DBD7] bg-white hover:bg-[#F7F8F4] text-[14px] font-semibold text-[#132F3B] transition"
          >
            Search descriptions
          </Link>
        </div>
      </div>

      <div className="bg-[#D9EEE5] text-[#132F3B] rounded-[12px] px-4 py-3 text-[13px]">
        The person is safe at {activeDeskName}. Staff can link this record to a family or a later missing report without creating a duplicate case.
      </div>

      {/* Live Lists: Missing Alerts (Public Disclosure) & Found Reports / Public Tips */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <section className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-3">
          <h2 className="font-heading text-[18px] font-bold text-[#132F3B]">
            Active missing reports
          </h2>
          {missingQuery.data?.map((r) => (
            <div key={r.id} className="border border-[#EAEEEA] rounded-[12px] p-3.5 space-y-1.5 text-[13px]">
              <div className="flex items-center justify-between">
                <span className="font-mono font-bold text-[#132F3B]">{r.report_ref}</span>
                <span className="px-2.5 py-0.5 rounded-lg bg-[#FFF1D9] text-[#5C4110] text-[11px] font-semibold">
                  {r.status}
                </span>
              </div>
              <div className="font-semibold text-[#132F3B]">
                {r.subject_name || "Unregistered"}{" "}
                {r.approx_age != null ? `(${r.approx_age} yrs)` : ""}
                {r.qr_tag_ref ? ` · QR ${r.qr_tag_ref}` : ""}
                {r.reg_id ? ` · ${r.reg_id}` : ""}
              </div>
              <div className="text-[#52646B]">
                Last seen: {r.last_seen_zone} · {r.clothing_desc || "No clothing noted"}
              </div>
              {r.last_found_zone && (
                <div className="text-[#087F70] font-medium">
                  Latest found location: {r.last_found_zone}
                </div>
              )}
              {r.guardian_phone && (
                <div className="text-[#4B5E65]">
                  Guardian: {r.guardian_name || "Guardian"} · {r.guardian_phone}
                </div>
              )}
              <div className="flex flex-wrap items-center gap-2 pt-1">
                <Link
                  to={`/staff/cases?missingId=${r.id}`}
                  className="inline-flex items-center px-3 py-1.5 rounded-lg bg-[#087F70] text-white text-xs font-semibold"
                >
                  Open in Cases →
                </Link>
                {canApproveDisclosure && (
                  <button
                    type="button"
                    onClick={() =>
                      disclosureMutation.mutate({ id: r.id, enable: !r.has_active_disclosure })
                    }
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 border border-[#D3DBD7] rounded-lg text-xs font-semibold hover:bg-[#F7F8F4]"
                  >
                    {r.has_active_disclosure ? (
                      <>
                        <EyeOff className="w-3.5 h-3.5 text-[#A33327]" />
                        Revoke public alert
                      </>
                    ) : (
                      <>
                        <Eye className="w-3.5 h-3.5 text-[#087F70]" />
                        Approve redacted public alert
                      </>
                    )}
                  </button>
                )}
              </div>
            </div>
          ))}
        </section>

        <section className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-3">
          <h2 className="font-heading text-[18px] font-bold text-[#132F3B]">
            Found records &amp; public tips
          </h2>
          {foundQuery.data?.map((f) => (
            <div key={f.id} className="border border-[#EAEEEA] rounded-[12px] p-3.5 space-y-1 text-[13px]">
              <div className="flex items-center justify-between">
                <span className="font-mono font-bold text-[#132F3B]">{f.report_ref}</span>
                <span className="px-2.5 py-0.5 rounded-lg bg-[#D9EEE5] text-[#087F70] text-[11px] font-semibold">
                  {f.identity_status} · {f.status}
                </span>
              </div>
              <div className="font-semibold text-[#132F3B]">
                {f.observed_name || "Identity unknown"}{" "}
                {f.approx_age != null ? `(~${f.approx_age} yrs)` : ""}
              </div>
              <div className="text-[#52646B]">
                Found at {f.found_zone} · {f.clothing_desc || "No clothing noted"}
              </div>
            </div>
          ))}

          {tipsQuery.data
            ?.filter((t) => t.triage_status === "NEW")
            .map((t) => (
              <div key={t.id} className="bg-[#FFF1D9]/60 border border-[#F2DCB1] rounded-[12px] p-3.5 space-y-2 text-[13px]">
                <div className="font-mono font-bold text-[#5C4110]">
                  {t.tip_ref} (Public sighting tip)
                </div>
                <p className="text-[#132F3B]">{t.description}</p>
                <div className="text-[#52646B]">Zone: {t.observed_zone}</div>
                <div className="flex gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => triageMutation.mutate({ tipId: t.id, action: "CONVERT" })}
                    className="px-3 py-1.5 bg-[#087F70] text-white rounded-lg text-xs font-semibold"
                  >
                    Convert to found record
                  </button>
                  <button
                    type="button"
                    onClick={() => triageMutation.mutate({ tipId: t.id, action: "DISMISSED" })}
                    className="px-3 py-1.5 bg-white border border-[#D3DBD7] rounded-lg text-xs font-semibold"
                  >
                    Dismiss
                  </button>
                </div>
              </div>
            ))}
        </section>
      </div>
    </div>
  );
}
