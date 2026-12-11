import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { BarChart3, Download } from "lucide-react";
import { API_BASE_URL, getAccessToken } from "../api/client";
import { fetchAnalyticsSummary } from "../api/ops";

export function AnalyticsDashboardPage() {
  const [deskFilter, setDeskFilter] = useState("");
  const analyticsQuery = useQuery({
    queryKey: ["analytics-summary", deskFilter],
    queryFn: () => fetchAnalyticsSummary(deskFilter || undefined),
    refetchInterval: 10000,
  });

  const handleExportCsv = async () => {
    const token = getAccessToken();
    const res = await fetch(`${API_BASE_URL}/admin/analytics/export`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      credentials: "include",
    });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "sangam-analytics.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  const data = analyticsQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="font-heading text-[28px] font-bold text-[#132F3B] flex items-center gap-2">
            <BarChart3 className="w-6 h-6 text-[#087F70]" aria-hidden="true" />
            Operational analytics
          </h1>
          <p className="text-[14px] text-[#52646B] mt-1">
            Live PostgreSQL aggregates; linked reports are excluded from unmatched queues to prevent double counting.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <select
            value={deskFilter}
            onChange={(e) => setDeskFilter(e.target.value)}
            className="h-10 px-3 border border-[#D3DBD7] rounded-[10px] text-[13px] bg-white"
          >
            <option value="">All Helpdesks</option>
            {data?.desk_activity.map((d) => (
              <option key={d.helpdesk_id} value={d.helpdesk_id}>
                {d.name} ({d.zone})
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={handleExportCsv}
            className="inline-flex items-center gap-1.5 px-4 h-10 bg-[#087F70] hover:bg-[#06695C] text-white rounded-[10px] text-[13px] font-semibold"
          >
            <Download className="w-4 h-4" />
            Export CSV
          </button>
        </div>
      </div>

      {data && (
        <>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
              <div className="text-xs text-slate-500">Registered Families / Members</div>
              <div className="text-2xl font-bold text-navy-900 mt-1">
                {data.total_families} / {data.total_registered_members}
              </div>
            </div>
            <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
              <div className="text-xs text-slate-500">Assigned Active QR Tags</div>
              <div className="text-2xl font-bold text-teal-700 mt-1">
                {data.tag_counts.ASSIGNED ?? 0}
              </div>
            </div>
            <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
              <div className="text-xs text-slate-500">Unmatched Missing / Found</div>
              <div className="text-2xl font-bold text-amber-700 mt-1">
                {data.active_unmatched_missing_reports} / {data.active_unmatched_found_reports}
              </div>
            </div>
            <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
              <div className="text-xs text-slate-500">Verified Reunited Cases</div>
              <div className="text-2xl font-bold text-emerald-700 mt-1">
                {data.reunited_cases}
              </div>
            </div>
            <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
              <div className="text-xs text-slate-500">Verification Queue</div>
              <div className="text-2xl font-bold text-navy-900 mt-1">
                {data.verification_queue_cases}
              </div>
            </div>
            <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
              <div className="text-xs text-slate-500">Escalated / Sync Conflicts</div>
              <div className="text-2xl font-bold text-red-700 mt-1">
                {data.escalated_cases} / {data.pending_sync_conflicts}
              </div>
            </div>
            <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
              <div className="text-xs text-slate-500">Avg Time to Initial Match</div>
              <div className="text-2xl font-bold text-navy-900 mt-1">
                {data.avg_minutes_to_initial_match != null
                  ? `${data.avg_minutes_to_initial_match}m`
                  : "N/A"}
              </div>
            </div>
            <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
              <div className="text-xs text-slate-500">Avg Time to Reunion</div>
              <div className="text-2xl font-bold text-emerald-700 mt-1">
                {data.avg_minutes_to_verified_reunion != null
                  ? `${data.avg_minutes_to_verified_reunion}m`
                  : "N/A"}
              </div>
            </div>
          </div>

          <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-700">
                <tr>
                  <th className="p-3">Desk</th>
                  <th className="p-3">Zone</th>
                  <th className="p-3">Status</th>
                  <th className="p-3">Found Reports</th>
                  <th className="p-3">Active Cases</th>
                  <th className="p-3">Reunited</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.desk_activity.map((d) => (
                  <tr key={d.helpdesk_id}>
                    <td className="p-3 font-semibold text-navy-900">
                      {d.name} <span className="font-mono text-slate-500">({d.code})</span>
                    </td>
                    <td className="p-3">{d.zone}</td>
                    <td className="p-3">{d.operating_status}</td>
                    <td className="p-3 font-semibold">{d.found_reports_count}</td>
                    <td className="p-3 font-semibold">{d.active_cases_count}</td>
                    <td className="p-3 font-semibold text-emerald-700">{d.reunited_cases_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
