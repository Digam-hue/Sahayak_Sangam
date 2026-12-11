import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { listStaffCases } from "../api/cases";
import { listStaffFoundReports, listStaffMissingReports } from "../api/reports";
import { OverviewAnalyticsCharts } from "../components/OverviewAnalyticsCharts";
import { useAuth } from "../features/auth/AuthContext";
import { offlineDb } from "../offline/db";

function formatShortTime(iso?: string | null): string {
  if (!iso) return "Just now";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "Just now";
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });
}

function padTwo(n: number): string {
  return String(n).padStart(2, "0");
}

export function StaffDashboardShell() {
  const { user } = useAuth();
  const [pendingSyncCount, setPendingSyncCount] = useState(0);
  const [showAllCases, setShowAllCases] = useState(false);

  const isOperatorOnly = user?.role === "REG_OPERATOR";

  const missingQuery = useQuery({
    queryKey: ["staff-missing-reports"],
    queryFn: listStaffMissingReports,
    enabled: Boolean(user) && !isOperatorOnly,
    refetchInterval: 10000,
  });
  const foundQuery = useQuery({
    queryKey: ["staff-found-reports"],
    queryFn: listStaffFoundReports,
    enabled: Boolean(user) && !isOperatorOnly,
    refetchInterval: 10000,
  });
  const casesQuery = useQuery({
    queryKey: ["staff-cases", ""],
    queryFn: () => listStaffCases(),
    enabled: Boolean(user) && !isOperatorOnly,
    refetchInterval: 10000,
  });

  useEffect(() => {
    offlineDb.outbox
      .toArray()
      .then((items) =>
        setPendingSyncCount(
          items.filter((i) => i.sync_state === "PENDING" || i.sync_state === "CONFLICT").length
        )
      )
      .catch(() => setPendingSyncCount(0));
  }, []);

  if (!user) return null;

  const missingReports = missingQuery.data ?? [];
  const foundReports = foundQuery.data ?? [];
  const cases = casesQuery.data ?? [];

  const openMissingCount = missingReports.filter(
    (r) => r.status !== "REUNITED" && r.status !== "CLOSED"
  ).length;
  const urgentMissingCount = missingReports.filter(
    (r) =>
      (r.priority === "URGENT" || r.priority === "HIGH") &&
      r.status !== "REUNITED" &&
      r.status !== "CLOSED"
  ).length;
  const peopleAtDesksCount = foundReports.filter(
    (r) => r.status !== "REUNITED" && r.status !== "CLOSED"
  ).length;
  const closedLinkedReportIds = new Set(
    cases
      .filter((c) => c.status === "REUNITED" || c.status === "CLOSED")
      .map((c) => c.missing_report_id)
      .filter(Boolean)
  );
  const directClosedMissingCount = missingReports.filter(
    (r) =>
      (r.status === "REUNITED" || r.status === "CLOSED") &&
      !closedLinkedReportIds.has(r.id)
  ).length;
  const reunitedCount =
    cases.filter((c) => c.status === "REUNITED" || c.status === "CLOSED").length +
    directClosedMissingCount;

  // Build "All database cases" rows directly from PostgreSQL records without truncation
  type AttentionRow = {
    id: string;
    ref: string;
    label: string;
    details: string;
    status: string;
    isSolved: boolean;
    lastUpdate: string;
    linkTo: string;
    sortTime: number;
  };

  const attentionRows: AttentionRow[] = [];
  const linkedMissingIds = new Set(
    cases.map((c) => c.missing_report_id).filter(Boolean)
  );

  for (const m of missingReports) {
    const loc = m.last_found_zone
      ? `Found: ${m.last_found_zone}`
      : `Last seen: ${m.last_seen_zone}`;
    const contact = m.guardian_phone ? ` · ${m.guardian_phone}` : "";
    const isSolved = m.status === "CLOSED" || m.status === "REUNITED";
    const ts = m.last_found_at || m.created_at;
    attentionRows.push({
      id: `mr-${m.id}`,
      ref: m.report_ref,
      label: `${m.report_ref} · ${m.subject_name || "Pilgrim"}`,
      details: `${m.qr_tag_ref || "No QR"} · ${m.reg_id || "No Reg ID"}${contact}`,
      status: isSolved
        ? "Case Solved"
        : m.status === "POTENTIAL_MATCH"
          ? "Possible match"
          : m.last_found_zone
            ? "Location updated"
            : m.status,
      isSolved,
      lastUpdate: `${loc} · ${formatShortTime(ts)}`,
      linkTo: m.linked_case_id
        ? `/staff/cases?caseId=${m.linked_case_id}&missingId=${m.id}`
        : `/staff/cases?missingId=${m.id}`,
      sortTime: new Date(ts).getTime() || 0,
    });
  }

  for (const c of cases) {
    if (c.missing_report_id && linkedMissingIds.has(c.missing_report_id)) {
      continue;
    }
    const isSolved = c.status === "REUNITED" || c.status === "CLOSED";
    attentionRows.push({
      id: `rc-${c.id}`,
      ref: c.case_ref,
      label: `${c.case_ref} · ${c.subject_name || c.found_report_ref || "Unregistered subject"}`,
      details: `${c.qr_tag_ref || "No QR"} · ${c.reg_id || "No Reg ID"}${c.guardian_phone ? ` · ${c.guardian_phone}` : ""}`,
      status:
        c.status === "APPROVED"
          ? "Approved handover"
          : isSolved
            ? "Case Solved"
            : "Verification pending",
      isSolved,
      lastUpdate: `${c.current_helpdesk_name || "Helpdesk"} · ${formatShortTime(c.updated_at)}`,
      linkTo: `/staff/cases?caseId=${c.id}`,
      sortTime: new Date(c.updated_at).getTime() || 0,
    });
  }

  for (const f of foundReports.filter((x) => x.status !== "REUNITED" && x.status !== "CLOSED")) {
    attentionRows.push({
      id: `fr-${f.id}`,
      ref: f.report_ref,
      label: `${f.report_ref} · ${f.observed_name || "Unknown person"}`,
      details: `${f.clothing_desc || "Found record"} · ${f.identity_status}`,
      status: "Found first",
      isSolved: false,
      lastUpdate: `${f.found_zone} · ${formatShortTime(f.found_at)}`,
      linkTo: `/staff/reports`,
      sortTime: new Date(f.found_at).getTime() || 0,
    });
  }

  attentionRows.sort((a, b) => b.sortTime - a.sortTime);
  const visibleAttentionRows = showAllCases ? attentionRows : attentionRows.slice(0, 3);

  const todayLabel = new Date().toLocaleDateString("en-US", { weekday: "long" });

  return (
    <div className="space-y-6">
      {/* Screen 17 · Helpdesk overview header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="font-heading text-[28px] leading-[1.2] font-bold text-[#132F3B]">
            Every reunion starts here.
          </h1>
          <p className="text-[14px] text-[#52646B] mt-1">
            {todayLabel}’s desk overview · live PostgreSQL database state
          </p>
        </div>

        <Link
          to={isOperatorOnly ? "/staff/qr-inventory?view=register" : "/staff/reports?action=new-found"}
          className="inline-flex items-center justify-center px-5 h-11 rounded-[12px] bg-[#087F70] hover:bg-[#06695C] text-white text-[14px] font-semibold shrink-0 transition"
        >
          {isOperatorOnly ? "Register family" : "Create found report"}
        </Link>
      </div>

      {/* 4 KPI Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-1.5">
          <div className="text-[13px] text-[#52646B]">Open missing cases</div>
          <div className="font-heading text-[32px] font-bold text-[#132F3B] tabular-nums">
            {padTwo(openMissingCount)}
          </div>
          <div className="text-[12px] text-[#52646B]">
            {urgentMissingCount} need priority attention
          </div>
        </div>

        <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-1.5">
          <div className="text-[13px] text-[#52646B]">People at helpdesks</div>
          <div className="font-heading text-[32px] font-bold text-[#132F3B] tabular-nums">
            {padTwo(peopleAtDesksCount)}
          </div>
          <div className="text-[12px] text-[#52646B]">Awaiting family verification</div>
        </div>

        <div className="bg-white border border-[#DDE3DF] p-5 border-[#DDE3DF] rounded-[16px] space-y-1.5">
          <div className="text-[13px] text-[#52646B]">Reunited today</div>
          <div className="font-heading text-[32px] font-bold text-[#132F3B] tabular-nums">
            {padTwo(reunitedCount)}
          </div>
          <div className="text-[12px] text-[#52646B]">Officer-confirmed handovers</div>
        </div>

        <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-1.5">
          <div className="text-[13px] text-[#52646B]">Pending sync</div>
          <div className="font-heading text-[32px] font-bold text-[#132F3B] tabular-nums">
            {padTwo(pendingSyncCount)}
          </div>
          <div className="text-[12px] text-[#52646B]">Saved on this device</div>
        </div>
      </div>

      {/* Full-width All Database Cases Card (Recent 3 + View more) */}
      <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <h2 className="font-heading text-[20px] font-bold text-[#132F3B]">
              All database cases ({attentionRows.length})
            </h2>
            {!isOperatorOnly && attentionRows.length > 3 && (
              <button
                type="button"
                onClick={() => setShowAllCases((v) => !v)}
                className="px-3 py-1.5 rounded-lg bg-[#D9EEE5] hover:bg-[#C6E5D9] text-[#087F70] text-[12px] font-bold transition"
              >
                {showAllCases ? "Show recent 3" : `View more (${attentionRows.length - 3})`}
              </button>
            )}
          </div>
          {!isOperatorOnly && (
            <Link
              to="/staff/cases"
              className="text-[13px] font-semibold text-[#087F70] hover:underline"
            >
              Open full Cases board →
            </Link>
          )}
        </div>

        {isOperatorOnly ? (
          <div className="space-y-3 text-[14px] text-[#4B5E65]">
            <p>
              Signed in as Registration Operator ({user.full_name}). Register families or manage wristbands from QR inventory.
            </p>
            <Link
              to="/staff/qr-inventory?view=register"
              className="inline-flex items-center justify-center w-full h-11 rounded-[12px] border border-[#D3DBD7] text-[14px] font-semibold text-[#132F3B] hover:bg-[#F7F8F4]"
            >
              Open family registration
            </Link>
          </div>
        ) : attentionRows.length === 0 ? (
          <p className="text-[14px] text-[#52646B]">
            No missing or found cases recorded yet.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-[14px]">
              <thead>
                <tr className="bg-[#F7F8F4] text-[11px] uppercase tracking-[0.05em] text-[#52646B]">
                  <th className="py-2.5 px-3 font-semibold rounded-l-lg">CASE / PERSON</th>
                  <th className="py-2.5 px-3 font-semibold">STATUS</th>
                  <th className="py-2.5 px-3 font-semibold rounded-r-lg">LAST UPDATE</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EAEEEA]">
                {visibleAttentionRows.map((row) => (
                  <tr key={row.id} className="hover:bg-[#FAFBF9]">
                    <td className="py-3 px-3">
                      <Link to={row.linkTo} className="font-semibold text-[#132F3B] hover:text-[#087F70] block">
                        {row.label}
                      </Link>
                      <div className="text-[12px] text-[#52646B]">{row.details}</div>
                    </td>
                    <td className="py-3 px-3 font-medium">
                      <span
                        className={`inline-block px-2.5 py-1 rounded-lg text-[12px] font-semibold ${
                          row.isSolved
                            ? "bg-[#D9EEE5] text-[#087F70]"
                            : "bg-[#FCEBE7] text-[#A33327]"
                        }`}
                      >
                        {row.status}
                      </span>
                    </td>
                    <td className="py-3 px-3 text-[#52646B]">{row.lastUpdate}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Live Visualizations from PostgreSQL */}
      {!isOperatorOnly && (
        <OverviewAnalyticsCharts
          missingReports={missingReports}
          foundReports={foundReports}
          cases={cases}
        />
      )}

      {/* Bottom Governance Notice */}
      <div className="bg-[#FFF1D9] text-[#5C4110] rounded-[12px] px-4 py-3 text-[13px]">
        Face and description matches are suggestions. Only an authorised officer can approve a verified handover.
      </div>
    </div>
  );
}
