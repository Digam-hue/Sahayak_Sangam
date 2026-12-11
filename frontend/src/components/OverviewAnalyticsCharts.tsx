import { useEffect, useState } from "react";
import { ReunificationCaseItem } from "../api/cases";
import { FoundReportItem, MissingReportItem } from "../api/reports";

interface OverviewAnalyticsChartsProps {
  missingReports: MissingReportItem[];
  foundReports: FoundReportItem[];
  cases: ReunificationCaseItem[];
}

function normalizeZoneLabel(raw?: string | null): string | null {
  const cleaned = (raw || "").trim().replace(/\s+/g, " ");
  if (!cleaned) return null;
  // Title-case cleanly while preserving abbreviations/numbers
  return cleaned
    .split(" ")
    .map((w) => (w.length <= 2 ? w.toUpperCase() : w.charAt(0).toUpperCase() + w.slice(1)))
    .join(" ");
}

export function OverviewAnalyticsCharts({
  missingReports,
  foundReports,
  cases,
}: OverviewAnalyticsChartsProps) {
  // 1. Registered vs Solved counts (no double counting between linked MissingReport & ReunificationCase)
  const linkedMissingIds = new Set(
    cases.map((c) => c.missing_report_id).filter((id): id is string => Boolean(id)),
  );
  const unlinkedCases = cases.filter(
    (c) => !c.missing_report_id || !linkedMissingIds.has(c.missing_report_id),
  );

  const solvedMissing = missingReports.filter(
    (r) => r.status === "CLOSED" || r.status === "REUNITED",
  ).length;
  const solvedUnlinkedCases = unlinkedCases.filter(
    (c) => c.status === "CLOSED" || c.status === "REUNITED",
  ).length;
  const solvedCount = solvedMissing + solvedUnlinkedCases;

  const activeMissingCount = missingReports.filter(
    (r) => r.status !== "CLOSED" && r.status !== "REUNITED",
  ).length;
  const activeFoundCount = foundReports.filter(
    (f) => f.status !== "CLOSED" && f.status !== "REUNITED",
  ).length;
  const activeUnlinkedCases = unlinkedCases.filter(
    (c) => c.status !== "CLOSED" && c.status !== "REUNITED",
  ).length;

  const totalMissingRegistered = missingReports.length + unlinkedCases.length;
  const totalChartItems = solvedCount + activeMissingCount + activeFoundCount + activeUnlinkedCases;
  const solvedPct =
    totalMissingRegistered > 0 ? Math.round((solvedCount / totalMissingRegistered) * 100) : 0;

  const [hoveredLabel, setHoveredLabel] = useState<string | null>(null);
  const [sweepStarted, setSweepStarted] = useState(false);
  const [animatedPct, setAnimatedPct] = useState(0);

  // SVG Donut math (circumference = 2 * pi * 42 ~= 263.89)
  const radius = 42;
  const circumference = 2 * Math.PI * radius;
  const segments = [
    {
      label: "Cases Solved",
      shortLabel: "Solved",
      value: solvedCount,
      color: "#087F70",
      bgClass: "bg-[#087F70]",
    },
    {
      label: "Active Missing",
      shortLabel: "Missing",
      value: activeMissingCount + activeUnlinkedCases,
      color: "#A33327",
      bgClass: "bg-[#A33327]",
    },
    {
      label: "Found at Helpdesks",
      shortLabel: "Found",
      value: activeFoundCount,
      color: "#D97706",
      bgClass: "bg-[#D97706]",
    },
  ];

  let offsetAcc = 0;
  const arcs = segments.map((seg) => {
    const ratio = totalChartItems > 0 ? seg.value / totalChartItems : 0;
    const length = ratio * circumference;
    const arc = {
      ...seg,
      pct: totalChartItems > 0 ? Math.round(ratio * 100) : 0,
      length,
      dasharray: `${length} ${circumference}`,
      dashoffset: -offsetAcc,
    };
    offsetAcc += length;
    return arc;
  });

  const focusedArc = hoveredLabel ? arcs.find((a) => a.label === hoveredLabel) ?? null : null;
  const targetCenterPct = focusedArc ? focusedArc.pct : solvedPct;
  const centerLabel = focusedArc ? focusedArc.shortLabel : "Solved";
  const centerColor = focusedArc ? focusedArc.color : "#132F3B";

  // Trigger clockwise sweep-in on mount / live count change
  useEffect(() => {
    setSweepStarted(false);
    let raf2: number | null = null;
    const raf1 = window.requestAnimationFrame(() => {
      raf2 = window.requestAnimationFrame(() => setSweepStarted(true));
    });
    return () => {
      window.cancelAnimationFrame(raf1);
      if (raf2 !== null) window.cancelAnimationFrame(raf2);
    };
  }, [solvedCount, activeMissingCount, activeFoundCount, activeUnlinkedCases]);

  // Smooth dynamic count-up for the center percentage
  useEffect(() => {
    const startVal = animatedPct;
    const endVal = targetCenterPct;
    if (startVal === endVal) return;

    const duration = 650;
    const startTime = performance.now();
    let frameId = 0;

    const tick = (now: number) => {
      const elapsed = now - startTime;
      const t = Math.min(1, elapsed / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      setAnimatedPct(Math.round(startVal + (endVal - startVal) * eased));
      if (t < 1) {
        frameId = window.requestAnimationFrame(tick);
      }
    };

    frameId = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(frameId);
  }, [targetCenterPct]);

  // 2. Density across Ghats / Zones (real PostgreSQL zone aggregation)
  const zoneCounts = new Map<string, { label: string; count: number; solved: number }>();
  const addZoneCount = (rawZone: string | null | undefined, isSolved: boolean) => {
    const label = normalizeZoneLabel(rawZone);
    if (!label) return;
    const key = label.toLowerCase();
    const prev = zoneCounts.get(key) || { label, count: 0, solved: 0 };
    prev.count += 1;
    if (isSolved) prev.solved += 1;
    zoneCounts.set(key, prev);
  };

  for (const r of missingReports) {
    const isSolved = r.status === "CLOSED" || r.status === "REUNITED";
    addZoneCount(r.last_seen_zone, isSolved);
    if (
      r.last_found_zone &&
      r.last_found_zone.trim().toLowerCase() !== r.last_seen_zone.trim().toLowerCase()
    ) {
      addZoneCount(r.last_found_zone, isSolved);
    }
  }
  for (const f of foundReports) {
    const isSolved = f.status === "CLOSED" || f.status === "REUNITED";
    addZoneCount(f.found_zone, isSolved);
  }

  const ghatDensity = Array.from(zoneCounts.values())
    .sort((a, b) => b.count - a.count)
    .slice(0, 7);
  const maxGhatCount = Math.max(1, ...ghatDensity.map((g) => g.count));

  // 3. Case Status Pipeline Bar Graph
  const pipelineBuckets = [
    {
      label: "Searching",
      count: missingReports.filter((r) => r.status === "OPEN" || r.status === "SEARCHING").length,
      color: "#3B82F6",
    },
    {
      label: "Potential Match",
      count: missingReports.filter((r) => r.status === "POTENTIAL_MATCH").length,
      color: "#D97706",
    },
    {
      label: "Verification",
      count:
        cases.filter((c) => c.status === "VERIFICATION_PENDING" || c.status === "APPROVED").length +
        missingReports.filter((r) => r.status === "LINKED" || r.status === "VERIFICATION_PENDING").length,
      color: "#6366F1",
    },
    {
      label: "Solved",
      count: solvedCount,
      color: "#087F70",
    },
  ];
  const maxPipeline = Math.max(1, ...pipelineBuckets.map((b) => b.count));

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
      {/* Pie / Donut Chart: Registered vs Solved */}
      <section className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-4">
        <div>
          <div className="text-[11px] font-bold uppercase tracking-[0.06em] text-[#087F70]">
            CASE RESOLUTION SHARE
          </div>
          <h2 className="font-heading text-[18px] font-bold text-[#132F3B]">
            Registered vs Solved
          </h2>
        </div>

        <div className="flex items-center gap-5">
          <div className="relative w-32 h-32 shrink-0">
            <svg
              key={`${solvedCount}-${activeMissingCount}-${activeFoundCount}-${activeUnlinkedCases}`}
              viewBox="0 0 110 110"
              className="w-full h-full animate-clockwise-donut"
              role="img"
              aria-label="Cases registered vs solved pie chart"
            >
              <circle
                cx="55"
                cy="55"
                r={radius}
                fill="transparent"
                stroke="#EAEEEA"
                strokeWidth="14"
              />
              {arcs.map((arc) =>
                arc.value > 0 ? (
                  <circle
                    key={arc.label}
                    cx="55"
                    cy="55"
                    r={radius}
                    fill="transparent"
                    stroke={arc.color}
                    strokeWidth={hoveredLabel === arc.label ? 17 : 14}
                    strokeDasharray={sweepStarted ? arc.dasharray : `0 ${circumference}`}
                    strokeDashoffset={sweepStarted ? arc.dashoffset : 0}
                    opacity={hoveredLabel && hoveredLabel !== arc.label ? 0.45 : 1}
                    onMouseEnter={() => setHoveredLabel(arc.label)}
                    onMouseLeave={() => setHoveredLabel(null)}
                    onClick={() =>
                      setHoveredLabel((prev) => (prev === arc.label ? null : arc.label))
                    }
                    className="cursor-pointer transition-all duration-700 ease-out"
                  >
                    <title>{`${arc.label}: ${arc.value} (${arc.pct}%)`}</title>
                  </circle>
                ) : null,
              )}
            </svg>
            <div className="absolute inset-0 flex flex-col items-center justify-center text-center pointer-events-none">
              <span
                className="font-heading text-[22px] font-bold tabular-nums transition-colors duration-300"
                style={{ color: centerColor }}
              >
                {animatedPct}%
              </span>
              <span className="text-[10px] font-semibold uppercase tracking-[0.04em] text-[#52646B]">
                {centerLabel}
              </span>
            </div>
          </div>

          <div className="flex-1 space-y-2.5 text-[13px]">
            <div className="pb-1.5 border-b border-[#EAEEEA] flex items-center justify-between">
              <span className="text-[#52646B]">Missing registered</span>
              <strong className="text-[#132F3B] tabular-nums">{totalMissingRegistered}</strong>
            </div>
            {arcs.map((arc) => (
              <button
                key={arc.label}
                type="button"
                onMouseEnter={() => setHoveredLabel(arc.label)}
                onMouseLeave={() => setHoveredLabel(null)}
                onClick={() =>
                  setHoveredLabel((prev) => (prev === arc.label ? null : arc.label))
                }
                className={`w-full flex items-center justify-between gap-2 rounded-lg px-1.5 py-0.5 text-left transition ${
                  hoveredLabel === arc.label ? "bg-[#F7F8F4] font-semibold" : ""
                }`}
              >
                <span className="flex items-center gap-2 text-[#4B5E65]">
                  <span className={`w-2.5 h-2.5 rounded-full shrink-0 ${arc.bgClass}`} />
                  {arc.label}
                </span>
                <span className="font-semibold text-[#132F3B] tabular-nums">
                  {arc.value}
                </span>
              </button>
            ))}
          </div>
        </div>
      </section>

      {/* Horizontal Bar Graph: Density Across Different Ghats / Zones */}
      <section className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-4">
        <div className="flex items-start justify-between gap-2">
          <div>
            <div className="text-[11px] font-bold uppercase tracking-[0.06em] text-[#087F70]">
              GHAT &amp; ZONE DENSITY
            </div>
            <h2 className="font-heading text-[18px] font-bold text-[#132F3B]">
              Cases across ghats
            </h2>
          </div>
          <span className="text-[11px] font-semibold text-[#52646B] bg-[#F7F8F4] px-2.5 py-1 rounded-lg">
            {zoneCounts.size} zones
          </span>
        </div>

        {ghatDensity.length === 0 ? (
          <p className="text-sm text-[#52646B]">No ghat / zone reports recorded yet.</p>
        ) : (
          <div className="space-y-2.5">
            {ghatDensity.map((g) => {
              const widthPct = Math.max(8, Math.round((g.count / maxGhatCount) * 100));
              return (
                <div key={g.label} className="space-y-1">
                  <div className="flex items-center justify-between text-[12px]">
                    <span className="font-medium text-[#132F3B] truncate pr-2">{g.label}</span>
                    <span className="text-[#52646B] tabular-nums shrink-0">
                      <strong className="text-[#132F3B]">{g.count}</strong>{" "}
                      {g.count === 1 ? "case" : "cases"}
                      {g.solved > 0 ? ` · ${g.solved} solved` : ""}
                    </span>
                  </div>
                  <div className="w-full h-2.5 rounded-full bg-[#EEF2EF] overflow-hidden">
                    <div
                      className="h-full rounded-full bg-[#087F70] transition-all"
                      style={{ width: `${widthPct}%` }}
                      title={`${g.label}: ${g.count} case(s)`}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Vertical Bar Graph: Resolution Pipeline Stages */}
      <section className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-4">
        <div>
          <div className="text-[11px] font-bold uppercase tracking-[0.06em] text-[#087F70]">
            LIVE PIPELINE BREAKDOWN
          </div>
          <h2 className="font-heading text-[18px] font-bold text-[#132F3B]">
            Case status distribution
          </h2>
        </div>

        <div className="h-44 flex items-end justify-between gap-3 pt-4 border-b border-[#EAEEEA] pb-2">
          {pipelineBuckets.map((bucket) => {
            const heightPct =
              bucket.count === 0 ? 4 : Math.max(14, Math.round((bucket.count / maxPipeline) * 100));
            return (
              <div
                key={bucket.label}
                className="flex-1 h-full flex flex-col items-center justify-end gap-1.5"
              >
                <span className="text-[13px] font-bold text-[#132F3B] tabular-nums">
                  {bucket.count}
                </span>
                <div className="w-full max-w-[44px] h-28 flex items-end justify-center bg-[#F7F8F4] rounded-t-lg overflow-hidden">
                  <div
                    className="w-full rounded-t-lg transition-all"
                    style={{
                      height: `${heightPct}%`,
                      backgroundColor: bucket.color,
                    }}
                    title={`${bucket.label}: ${bucket.count}`}
                  />
                </div>
                <span className="text-[11px] font-medium text-[#52646B] text-center leading-tight min-h-[28px] flex items-center">
                  {bucket.label}
                </span>
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}
