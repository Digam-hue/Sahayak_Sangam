import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { History } from "lucide-react";
import { listAuditLogs } from "../api/cases";

export function AuditViewerPage() {
  const [actionFilter, setActionFilter] = useState("");
  const auditQuery = useQuery({
    queryKey: ["audit-logs", actionFilter],
    queryFn: () => listAuditLogs(actionFilter || undefined),
    refetchInterval: 10000,
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="font-heading text-[28px] font-bold text-[#132F3B] flex items-center gap-2">
            <History className="w-6 h-6 text-[#087F70]" aria-hidden="true" />
            Immutable audit trail
          </h1>
          <p className="text-[14px] text-[#52646B] mt-1">
            Append-only log of tag lifecycle, report mutations, linking, verification, and handovers.
          </p>
        </div>
        <input
          type="text"
          value={actionFilter}
          onChange={(e) => setActionFilter(e.target.value)}
          placeholder="Filter action (e.g. CASE_HANDOVER_COMPLETED)"
          className="h-10 px-3.5 border border-[#D3DBD7] bg-white rounded-[10px] text-[13px] w-full sm:w-72"
        />
      </div>

      <div className="bg-white border border-[#DDE3DF] rounded-[16px] overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 border-b border-slate-200 text-slate-700">
            <tr>
              <th className="p-3">Time</th>
              <th className="p-3">Actor Role</th>
              <th className="p-3">Action</th>
              <th className="p-3">Entity</th>
              <th className="p-3">Metadata</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {auditQuery.data?.map((log) => (
              <tr key={log.id}>
                <td className="p-3 whitespace-nowrap text-slate-500">
                  {new Date(log.created_at).toLocaleString()}
                </td>
                <td className="p-3 font-semibold text-navy-800">{log.actor_role}</td>
                <td className="p-3 font-mono text-teal-800">{log.action}</td>
                <td className="p-3">{log.entity_type}</td>
                <td className="p-3 font-mono text-[11px] text-slate-600">
                  {JSON.stringify(log.audit_metadata)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
