import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router-dom";
import { ApiClientError, fetchPublicHelpdesks } from "../api/client";
import {
  addCaseNote,
  closeStaffReunificationCase,
  completeHandover,
  escalateCase,
  getCaseDetail,
  listStaffCases,
  unlinkCase,
  verifyCase,
} from "../api/cases";
import {
  MissingReportItem,
  VerifiedCaseClosePayload,
  closeStaffMissingCase,
  listStaffMissingReports,
  updateStaffMissingLocation,
} from "../api/reports";
import { LiveOpenStreetMap } from "../components/LiveOpenStreetMap";
import { QrScannerInput, extractTagTokenOrRef } from "../components/QrScannerInput";
import { useAuth } from "../features/auth/AuthContext";
import { getBrowserCoordinates, resolveZoneCoordinates, reverseGeocodeOSM } from "../utils/openStreetMap";

function formatShortTime(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });
}

function getInitials(name?: string | null): string {
  const parts = (name || "SS").trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "SS";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

export function StaffCasesPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const initialCaseId = searchParams.get("caseId");
  const initialMissingId = searchParams.get("missingId");

  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(initialCaseId);
  const [selectedReportId, setSelectedReportId] = useState<string | null>(initialMissingId);
  const [boardFilter, setBoardFilter] = useState<"ALL" | "ACTIVE" | "SOLVED">("ALL");
  const [nameFilter, setNameFilter] = useState("");
  const [idFilter, setIdFilter] = useState("");
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [statusBanner, setStatusBanner] = useState<string | null>(null);

  const [verMethod, setVerMethod] = useState("GOVT_ID_AND_FAMILY_QUESTIONS");
  const [verEvidence, setVerEvidence] = useState("");
  const [recipientName, setRecipientName] = useState("");
  const [recipientRel, setRecipientRel] = useState("Guardian");
  const [handoverNote, setHandoverNote] = useState("");
  const [noteText, setNoteText] = useState("");
  const [reasonInput, setReasonInput] = useState("");

  // Staff location update & parent handover close state for missing pilgrim cases
  const [locHelpdeskId, setLocHelpdeskId] = useState("");
  const [locLabel, setLocLabel] = useState("");
  const [locLat, setLocLat] = useState<number | null>(null);
  const [locLng, setLocLng] = useState<number | null>(null);
  const [locNotes, setLocNotes] = useState("");
  const [locGpsBusy, setLocGpsBusy] = useState(false);
  const [parentQrToken, setParentQrToken] = useState("");
  const [closeParentName, setCloseParentName] = useState("");
  const [closeParentPhone, setCloseParentPhone] = useState("");
  const [fallbackMapCoords, setFallbackMapCoords] = useState<{ lat: number; lng: number } | null>(null);

  const helpdesksQuery = useQuery({
    queryKey: ["public-helpdesks"],
    queryFn: () => fetchPublicHelpdesks(),
  });

  const missingReportsQuery = useQuery({
    queryKey: ["staff-missing-reports"],
    queryFn: listStaffMissingReports,
    refetchInterval: 10000,
  });

  const casesQuery = useQuery({
    queryKey: ["staff-cases"],
    queryFn: () => listStaffCases(),
    refetchInterval: 10000,
  });

  const selectedMissingReport: MissingReportItem | null =
    selectedReportId
      ? (missingReportsQuery.data ?? []).find((r) => r.id === selectedReportId) ?? null
      : null;

  useEffect(() => {
    if (!selectedMissingReport) return;
    if (!locHelpdeskId && user?.helpdesks?.[0]?.helpdesk_id) {
      setLocHelpdeskId(user.helpdesks[0].helpdesk_id);
    }
  }, [selectedMissingReport?.id, user?.helpdesks]);

  useEffect(() => {
    if (!selectedMissingReport) {
      setFallbackMapCoords(null);
      return;
    }
    if (
      typeof selectedMissingReport.last_found_lat === "number" &&
      typeof selectedMissingReport.last_found_lng === "number"
    ) {
      setFallbackMapCoords({
        lat: selectedMissingReport.last_found_lat,
        lng: selectedMissingReport.last_found_lng,
      });
      return;
    }
    let cancelled = false;
    const zoneName = selectedMissingReport.last_found_zone || selectedMissingReport.last_seen_zone;
    void resolveZoneCoordinates(zoneName).then((coords) => {
      if (!cancelled) setFallbackMapCoords(coords);
    });
    return () => {
      cancelled = true;
    };
  }, [
    selectedMissingReport?.id,
    selectedMissingReport?.last_found_lat,
    selectedMissingReport?.last_found_lng,
    selectedMissingReport?.last_found_zone,
    selectedMissingReport?.last_seen_zone,
  ]);

  const handleBackToAllCases = () => {
    setSelectedReportId(null);
    setSelectedCaseId(null);
    setErrMsg(null);
    setStatusBanner(null);
    setSearchParams({});
  };

  const detailQuery = useQuery({
    queryKey: ["staff-case-detail", selectedCaseId],
    queryFn: () => getCaseDetail(selectedCaseId!),
    enabled: Boolean(selectedCaseId),
    refetchInterval: 10000,
  });

  const refreshCaseQueries = () => {
    queryClient.invalidateQueries({ queryKey: ["staff-cases"] });
    queryClient.invalidateQueries({ queryKey: ["staff-missing-reports"] });
    queryClient.invalidateQueries({ queryKey: ["staff-found-reports"] });
    queryClient.invalidateQueries({ queryKey: ["family-missing-reports"] });
    queryClient.invalidateQueries({ queryKey: ["family-cases"] });
    if (selectedCaseId) {
      queryClient.invalidateQueries({ queryKey: ["staff-case-detail", selectedCaseId] });
    }
    setErrMsg(null);
  };

  const updateMissingLocationMut = useMutation({
    mutationFn: () =>
      updateStaffMissingLocation(selectedMissingReport!.id, {
        helpdesk_id: locHelpdeskId || undefined,
        location_label: locLabel.trim() || undefined,
        lat: locLat ?? undefined,
        lng: locLng ?? undefined,
        notes: locNotes.trim() || undefined,
      }),
    onSuccess: (updated) => {
      setStatusBanner(
        `Location updated to "${updated.last_found_zone}" in database and consent parent notified.`
      );
      setLocLabel("");
      setLocNotes("");
      setLocLat(null);
      setLocLng(null);
      refreshCaseQueries();
    },
    onError: (e) =>
      setErrMsg(e instanceof ApiClientError ? e.message : "Failed to update pilgrim location"),
  });

  const buildClosePayload = (mode: "PARENT_QR" | "PARENT_DETAILS"): VerifiedCaseClosePayload => ({
    verification_mode: mode,
    parent_qr_token: mode === "PARENT_QR" ? parentQrToken.trim() : undefined,
    parent_name: mode === "PARENT_DETAILS" ? closeParentName.trim() : undefined,
    parent_phone: mode === "PARENT_DETAILS" ? closeParentPhone.trim() : undefined,
    recipient_name: mode === "PARENT_DETAILS" ? closeParentName.trim() : undefined,
    recipient_rel: "Parent / Guardian",
    helpdesk_id: locHelpdeskId || user?.helpdesks?.[0]?.helpdesk_id || undefined,
  });

  const canSubmitParentDetailsClose =
    closeParentName.trim().length >= 2 && closeParentPhone.trim().length >= 8;
  const canSubmitParentQrClose = parentQrToken.trim().length >= 3;

  const closeMissingCaseMut = useMutation({
    mutationFn: (mode: "PARENT_QR" | "PARENT_DETAILS") =>
      closeStaffMissingCase(selectedMissingReport!.id, buildClosePayload(mode)),
    onSuccess: (closed) => {
      setStatusBanner(
        `Case ${closed.report_ref} verified & closed in PostgreSQL across all roles.`
      );
      setParentQrToken("");
      setCloseParentName("");
      setCloseParentPhone("");
      refreshCaseQueries();
    },
    onError: (e) => setErrMsg(e instanceof ApiClientError ? e.message : "Verification / close failed"),
  });

  const closeReunificationMut = useMutation({
    mutationFn: (mode: "PARENT_QR" | "PARENT_DETAILS") =>
      closeStaffReunificationCase(selectedCaseId!, buildClosePayload(mode)),
    onSuccess: (closed) => {
      setStatusBanner(
        `Reunification case ${closed.case_ref} verified & closed across all roles.`
      );
      setParentQrToken("");
      setCloseParentName("");
      setCloseParentPhone("");
      refreshCaseQueries();
    },
    onError: (e) => setErrMsg(e instanceof ApiClientError ? e.message : "Verification / close failed"),
  });

  function renderVerifiedCloseSection(target: "MISSING" | "REUNIFICATION") {
    const isPending =
      target === "MISSING" ? closeMissingCaseMut.isPending : closeReunificationMut.isPending;
    const onSubmit = (mode: "PARENT_QR" | "PARENT_DETAILS") =>
      target === "MISSING" ? closeMissingCaseMut.mutate(mode) : closeReunificationMut.mutate(mode);

    return (
      <div className="bg-[#FFF9F8] border border-[#A33327]/25 rounded-[14px] p-4 space-y-4">
        <div>
          <h3 className="font-heading text-[17px] font-bold text-[#132F3B]">
            Submit pilgrim to consent parent &amp; close case
          </h3>
          <p className="text-[12px] text-[#52646B] mt-0.5">
            Verify the consent parent by entering their registered name and mobile number, or by scanning their same-family QR wristband below.
          </p>
        </div>

        <div className="space-y-2.5">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <div>
              <label className="block text-[12px] font-semibold text-[#132F3B] mb-1">
                Parent Name
              </label>
              <input
                type="text"
                value={closeParentName}
                onChange={(e) => setCloseParentName(e.target.value)}
                placeholder="Enter registered parent name"
                className={inputClass}
              />
            </div>
            <div>
              <label className="block text-[12px] font-semibold text-[#132F3B] mb-1">
                Parent Mobile Number
              </label>
              <input
                type="tel"
                value={closeParentPhone}
                onChange={(e) => setCloseParentPhone(e.target.value)}
                placeholder="Enter parent mobile (+91...)"
                className={inputClass}
              />
            </div>
          </div>

          <button
            type="button"
            disabled={isPending || !canSubmitParentDetailsClose}
            onClick={() => onSubmit("PARENT_DETAILS")}
            className="w-full h-11 rounded-[10px] bg-[#132F3B] hover:bg-[#087F70] disabled:opacity-50 text-white text-[14px] font-semibold transition"
          >
            {isPending ? "Verifying & closing..." : "Verify Parent Name & Mobile & Close Case"}
          </button>
        </div>

        <div className="relative flex items-center py-1">
          <div className="flex-grow border-t border-[#D3DBD7]" />
          <span className="mx-3 shrink-0 text-[11px] font-bold uppercase tracking-[0.06em] text-[#52646B]">
            OR CLOSE BY PARENT QR (SAME FAMILY ID)
          </span>
          <div className="flex-grow border-t border-[#D3DBD7]" />
        </div>

        <div className="space-y-2.5">
          <QrScannerInput
            hideCameraScanner
            onDetected={(val) => setParentQrToken(extractTagTokenOrRef(val))}
            onValueChange={(val) => setParentQrToken(val)}
            submitLabel="Load parent QR"
            placeholder="Scan or enter parent QR ref (e.g. IND-004)"
          />
          <button
            type="button"
            disabled={isPending || !canSubmitParentQrClose}
            onClick={() => onSubmit("PARENT_QR")}
            className="w-full h-11 rounded-[10px] bg-[#087F70] hover:bg-[#06695C] disabled:opacity-50 text-white text-[14px] font-semibold transition"
          >
            {isPending ? "Verifying family QR..." : "Verify Parent Family QR & Close Case"}
          </button>
        </div>
      </div>
    );
  }

  async function detectStaffBrowserGps() {
    setLocGpsBusy(true);
    setErrMsg(null);
    try {
      const coords = await getBrowserCoordinates();
      setLocLat(coords.lat);
      setLocLng(coords.lng);
      const osmPlace = await reverseGeocodeOSM(coords.lat, coords.lng);
      setLocLabel(osmPlace?.label || `GPS: ${coords.lat.toFixed(5)}, ${coords.lng.toFixed(5)}`);
    } catch (e) {
      setErrMsg(e instanceof Error ? e.message : "Could not capture GPS location");
    } finally {
      setLocGpsBusy(false);
    }
  }

  const verifyMut = useMutation({
    mutationFn: (outcome: "APPROVED" | "REJECTED" | "MORE_INFO") =>
      verifyCase(selectedCaseId!, {
        verification_method: verMethod,
        evidence_summary: verEvidence.trim() || "Identity, relationship and consent reviewed in person.",
        outcome,
      }),
    onSuccess: refreshCaseQueries,
    onError: (e) => setErrMsg(e instanceof ApiClientError ? e.message : "Verification failed"),
  });

  const handoverMut = useMutation({
    mutationFn: () =>
      completeHandover(selectedCaseId!, {
        handover_recipient_name: recipientName.trim() || "Verified guardian",
        handover_recipient_rel: recipientRel.trim() || "Guardian",
        notes: handoverNote.trim() || undefined,
        close_case: true,
      }),
    onSuccess: refreshCaseQueries,
    onError: (e) => setErrMsg(e instanceof ApiClientError ? e.message : "Handover failed"),
  });

  const unlinkMut = useMutation({
    mutationFn: () => unlinkCase(selectedCaseId!, { reason: reasonInput }),
    onSuccess: refreshCaseQueries,
    onError: (e) => setErrMsg(e instanceof ApiClientError ? e.message : "Unlink failed"),
  });

  const escalateMut = useMutation({
    mutationFn: () => escalateCase(selectedCaseId!, { reason: reasonInput }),
    onSuccess: refreshCaseQueries,
    onError: (e) => setErrMsg(e instanceof ApiClientError ? e.message : "Escalation failed"),
  });

  const noteMut = useMutation({
    mutationFn: () => addCaseNote(selectedCaseId!, { note_text: noteText, is_internal: true }),
    onSuccess: () => {
      setNoteText("");
      refreshCaseQueries();
    },
  });

  const isOfficerOrAdmin = user?.role === "OFFICER" || user?.role === "SUPER_ADMIN";
  const detail = detailQuery.data;
  const deskName = detail?.current_helpdesk_name || user?.helpdesks[0]?.name || "Assigned desk";

  const inputClass =
    "w-full h-11 px-3.5 bg-white border border-[#D3DBD7] rounded-[10px] text-[14px] text-[#132F3B] placeholder:text-[#8E9E99]";

  const missingReports = missingReportsQuery.data ?? [];
  const allReunificationCases = casesQuery.data ?? [];
  const linkedMissingIds = new Set(
    allReunificationCases.map((c) => c.missing_report_id).filter(Boolean)
  );
  const unlinkedReunificationCases = allReunificationCases.filter(
    (c) => !c.missing_report_id || !linkedMissingIds.has(c.missing_report_id)
  );

  const isOpeningMissingReport = Boolean(selectedMissingReport);
  const isOpeningUnlinkedCase = Boolean(!selectedMissingReport && selectedCaseId && detail);

  const totalBoardCount = missingReports.length + unlinkedReunificationCases.length;
  const activeBoardCount =
    missingReports.filter((r) => r.status !== "CLOSED" && r.status !== "REUNITED").length +
    unlinkedReunificationCases.filter((c) => c.status !== "CLOSED" && c.status !== "REUNITED").length;
  const solvedBoardCount = totalBoardCount - activeBoardCount;

  const normNameQ = nameFilter.trim().toLowerCase();
  const normIdQ = idFilter.trim().toLowerCase();

  function getMissingRowStatus(r: MissingReportItem): {
    label: "Case Solved" | "Found" | "Missing";
    className: string;
  } {
    if (r.status === "CLOSED" || r.status === "REUNITED") {
      return { label: "Case Solved", className: "bg-[#D9EEE5] text-[#087F70]" };
    }
    if (
      r.status === "LINKED" ||
      r.status === "VERIFICATION_PENDING" ||
      r.status === "POTENTIAL_MATCH" ||
      Boolean(r.last_found_zone)
    ) {
      return { label: "Found", className: "bg-[#FFF1D9] text-[#5C4110]" };
    }
    return { label: "Missing", className: "bg-[#FCEBE7] text-[#A33327]" };
  }

  function getUnlinkedCaseStatus(c: { status: string }): {
    label: "Case Solved" | "Found" | "Cancelled";
    className: string;
  } {
    if (c.status === "CLOSED" || c.status === "REUNITED") {
      return { label: "Case Solved", className: "bg-[#D9EEE5] text-[#087F70]" };
    }
    if (c.status === "CANCELLED") {
      return { label: "Cancelled", className: "bg-[#EEF1EF] text-[#52646B]" };
    }
    return { label: "Found", className: "bg-[#FFF1D9] text-[#5C4110]" };
  }

  const matchesNameAndId = (
    nameValues: Array<string | null | undefined>,
    idValues: Array<string | null | undefined>,
  ) => {
    const nameOk = !normNameQ || nameValues.some((v) => (v || "").toLowerCase().includes(normNameQ));
    const idOk = !normIdQ || idValues.some((v) => (v || "").toLowerCase().includes(normIdQ));
    return nameOk && idOk;
  };

  const filteredMissingReports = missingReports.filter((r) => {
    const isSolved = r.status === "CLOSED" || r.status === "REUNITED";
    if (boardFilter === "ACTIVE" && isSolved) return false;
    if (boardFilter === "SOLVED" && !isSolved) return false;
    return matchesNameAndId(
      [r.subject_name, r.guardian_name],
      [r.report_ref, r.qr_tag_ref, r.reg_id, r.guardian_phone, r.linked_case_ref],
    );
  });

  const filteredUnlinkedCases = unlinkedReunificationCases.filter((c) => {
    const isSolved = c.status === "CLOSED" || c.status === "REUNITED";
    if (boardFilter === "ACTIVE" && isSolved) return false;
    if (boardFilter === "SOLVED" && !isSolved) return false;
    return matchesNameAndId(
      [c.subject_name, c.guardian_name],
      [c.case_ref, c.missing_report_ref, c.found_report_ref, c.qr_tag_ref, c.reg_id, c.guardian_phone],
    );
  });

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          {(isOpeningMissingReport || isOpeningUnlinkedCase) && (
            <button
              type="button"
              onClick={handleBackToAllCases}
              className="inline-flex items-center gap-1.5 text-[13px] font-semibold text-[#087F70] hover:underline mb-1.5"
            >
              ← Back to all cases
            </button>
          )}
          <h1 className="font-heading text-[28px] leading-[1.2] font-bold text-[#132F3B]">
            {selectedMissingReport
              ? selectedMissingReport.status === "CLOSED" || selectedMissingReport.status === "REUNITED"
                ? `${selectedMissingReport.subject_name || "Pilgrim"} · Case Solved`
                : `${selectedMissingReport.subject_name || "Pilgrim"} · ${selectedMissingReport.report_ref}`
              : detail
                ? detail.status === "REUNITED" || detail.status === "CLOSED"
                  ? `${detail.subject_name || "Subject"} · Case Solved`
                  : `${detail.subject_name || "Subject"} · ${detail.case_ref}`
                : `All cases (${totalBoardCount})`}
          </h1>
          {(selectedMissingReport || detail) && (
            <p className="text-[14px] text-[#52646B] mt-1">
              {selectedMissingReport
                ? `Missing case report ${selectedMissingReport.report_ref}${selectedMissingReport.qr_tag_ref ? ` · QR ${selectedMissingReport.qr_tag_ref}` : ""}${selectedMissingReport.reg_id ? ` · Reg ${selectedMissingReport.reg_id}` : ""}`
                : `Case ${detail?.case_ref} · Found record ${detail?.found_report_ref}`}
            </p>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2.5 shrink-0">
          {!isOpeningMissingReport && !isOpeningUnlinkedCase && (
            <>
              <input
                type="search"
                value={nameFilter}
                onChange={(e) => setNameFilter(e.target.value)}
                placeholder="Search by name..."
                aria-label="Search by name"
                className="h-10 w-48 px-3.5 bg-white border border-[#D3DBD7] rounded-[10px] text-[13px] text-[#132F3B] placeholder:text-[#8E9E99]"
              />
              <input
                type="search"
                value={idFilter}
                onChange={(e) => setIdFilter(e.target.value)}
                placeholder="Search by MR / ID..."
                aria-label="Search by ID"
                className="h-10 w-48 px-3.5 bg-white border border-[#D3DBD7] rounded-[10px] text-[13px] text-[#132F3B] placeholder:text-[#8E9E99]"
              />
              <div className="inline-flex rounded-[10px] border border-[#D3DBD7] bg-white p-1">
                {(
                  [
                    { key: "ALL", label: `All (${totalBoardCount})` },
                    { key: "ACTIVE", label: `Active (${activeBoardCount})` },
                    { key: "SOLVED", label: `Case Solved (${solvedBoardCount})` },
                  ] as const
                ).map((tab) => (
                  <button
                    key={tab.key}
                    type="button"
                    onClick={() => setBoardFilter(tab.key)}
                    className={`px-3 h-8 rounded-[7px] text-[12px] font-semibold transition ${
                      boardFilter === tab.key
                        ? "bg-[#132F3B] text-white"
                        : "text-[#4B5E65] hover:bg-[#F7F8F4]"
                    }`}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>
            </>
          )}
          <Link
            to="/staff/reports"
            className="inline-flex items-center px-4 h-10 rounded-[10px] border border-[#D3DBD7] bg-white hover:bg-[#F7F8F4] text-[13px] font-semibold text-[#132F3B]"
          >
            Reports &amp; intake
          </Link>
        </div>
      </div>

      {errMsg && (
        <div role="alert" className="bg-[#FCEBE7] text-[#A33327] text-sm rounded-[12px] p-3.5">
          {errMsg}
        </div>
      )}

      {statusBanner && (
        <div className="bg-[#D9EEE5] text-[#087F70] text-sm font-medium rounded-[12px] p-3.5">
          {statusBanner}
        </div>
      )}

      {/* Borderless Table View of All Cases */}
      {!isOpeningMissingReport && !isOpeningUnlinkedCase && (
        <div className="w-full overflow-x-auto bg-white rounded-[16px] p-2">
          {filteredMissingReports.length === 0 && filteredUnlinkedCases.length === 0 ? (
            <div className="p-8 text-center text-[14px] text-[#52646B]">
              No cases match your search or filter.
            </div>
          ) : (
            <table className="w-full border-collapse border-0 text-left">
              <thead>
                <tr className="border-0 text-[11px] font-bold uppercase tracking-[0.06em] text-[#52646B]">
                  <th className="py-3 px-4 font-bold border-0">MR Number</th>
                  <th className="py-3 px-4 font-bold border-0">Name</th>
                  <th className="py-3 px-4 font-bold border-0">Guardian / Parent Ph No.</th>
                  <th className="py-3 px-4 font-bold border-0">Status</th>
                  <th className="py-3 px-4 font-bold border-0">Location</th>
                </tr>
              </thead>
              <tbody className="border-0">
                {filteredMissingReports.map((r) => {
                  const rowStatus = getMissingRowStatus(r);
                  const locationText = r.last_found_zone || r.last_seen_zone || "—";
                  const openMissingCard = () => {
                    setSelectedReportId(r.id);
                    setSelectedCaseId(r.linked_case_id || null);
                    setSearchParams(
                      r.linked_case_id
                        ? { missingId: r.id, caseId: r.linked_case_id }
                        : { missingId: r.id },
                    );
                  };

                  return (
                    <tr
                      key={`mr-${r.id}`}
                      tabIndex={0}
                      onClick={openMissingCard}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          openMissingCard();
                        }
                      }}
                      className="border-0 cursor-pointer transition-colors hover:bg-[#F7F8F4] focus:bg-[#F7F8F4] focus:outline-none"
                    >
                      <td className="py-3.5 px-4 border-0 align-middle">
                        <div className="font-mono text-[13px] font-bold text-[#087F70]">
                          {r.report_ref}
                        </div>
                        {(r.qr_tag_ref || r.reg_id) && (
                          <div className="text-[11px] text-[#52646B]">
                            {[r.qr_tag_ref, r.reg_id].filter(Boolean).join(" · ")}
                          </div>
                        )}
                      </td>

                      <td className="py-3.5 px-4 border-0 align-middle">
                        <div className="font-heading text-[15px] font-bold text-[#132F3B]">
                          {r.subject_name || "Registered Pilgrim"}
                        </div>
                      </td>

                      <td className="py-3.5 px-4 border-0 align-middle">
                        <div className="text-[13px] font-semibold text-[#132F3B]">
                          {r.guardian_phone || "—"}
                        </div>
                        {r.guardian_name && (
                          <div className="text-[11px] text-[#52646B]">{r.guardian_name}</div>
                        )}
                      </td>

                      <td className="py-3.5 px-4 border-0 align-middle">
                        <span
                          className={`inline-block px-2.5 py-1 rounded-full text-[11px] font-bold uppercase tracking-[0.04em] ${rowStatus.className}`}
                        >
                          {rowStatus.label}
                        </span>
                      </td>

                      <td className="py-3.5 px-4 border-0 align-middle text-[13px] text-[#4B5E65]">
                        {locationText}
                      </td>
                    </tr>
                  );
                })}

                {filteredUnlinkedCases.map((c) => {
                  const rowStatus = getUnlinkedCaseStatus(c);
                  const locationText =
                    c.last_found_zone ||
                    c.current_helpdesk_zone ||
                    c.current_helpdesk_name ||
                    c.last_seen_zone ||
                    "—";
                  const openCaseCard = () => {
                    setSelectedReportId(null);
                    setSelectedCaseId(c.id);
                    setSearchParams({ caseId: c.id });
                  };

                  return (
                    <tr
                      key={`rc-${c.id}`}
                      tabIndex={0}
                      onClick={openCaseCard}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          openCaseCard();
                        }
                      }}
                      className="border-0 cursor-pointer transition-colors hover:bg-[#F7F8F4] focus:bg-[#F7F8F4] focus:outline-none"
                    >
                      <td className="py-3.5 px-4 border-0 align-middle">
                        <div className="font-mono text-[13px] font-bold text-[#087F70]">
                          {c.missing_report_ref || c.case_ref}
                        </div>
                        {(c.qr_tag_ref || c.reg_id) && (
                          <div className="text-[11px] text-[#52646B]">
                            {[c.qr_tag_ref, c.reg_id].filter(Boolean).join(" · ")}
                          </div>
                        )}
                      </td>

                      <td className="py-3.5 px-4 border-0 align-middle">
                        <div className="font-heading text-[15px] font-bold text-[#132F3B]">
                          {c.subject_name || c.found_report_ref || "Unregistered Subject"}
                        </div>
                      </td>

                      <td className="py-3.5 px-4 border-0 align-middle">
                        <div className="text-[13px] font-semibold text-[#132F3B]">
                          {c.guardian_phone || "—"}
                        </div>
                        {c.guardian_name && (
                          <div className="text-[11px] text-[#52646B]">{c.guardian_name}</div>
                        )}
                      </td>

                      <td className="py-3.5 px-4 border-0 align-middle">
                        <span
                          className={`inline-block px-2.5 py-1 rounded-full text-[11px] font-bold uppercase tracking-[0.04em] ${rowStatus.className}`}
                        >
                          {rowStatus.label}
                        </span>
                      </td>

                      <td className="py-3.5 px-4 border-0 align-middle text-[13px] text-[#4B5E65]">
                        {locationText}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      )}

      {/* Detailed Missing Case Report View (Active OR Solved Case Archive) */}
      {selectedMissingReport && (
        <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-5">
          {(selectedMissingReport.status === "CLOSED" || selectedMissingReport.status === "REUNITED") && (
            <div className="bg-[#D9EEE5] rounded-[14px] p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
              <div>
                <span className="inline-block bg-white text-[#087F70] text-[11px] font-bold tracking-[0.06em] uppercase px-3 py-1 rounded-lg mb-1.5">
                  CASE SOLVED
                </span>
                <div className="text-[15px] font-bold text-[#132F3B]">
                  Case Solved · Handover to consent parent verified &amp; recorded in PostgreSQL
                </div>
              </div>
              <button
                type="button"
                onClick={handleBackToAllCases}
                className="px-4 h-10 rounded-[10px] bg-white border border-[#D3DBD7] text-[13px] font-semibold text-[#132F3B] shrink-0"
              >
                Back to all cases
              </button>
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 items-start">
            {/* Full Confidential Case Report & Live Map */}
            <div className="bg-[#F7F8F4] border border-[#DDE3DF] rounded-[14px] p-5 space-y-3.5">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-[11px] font-bold uppercase tracking-[0.05em] text-[#087F70]">
                    {selectedMissingReport.report_ref}
                    {selectedMissingReport.qr_tag_ref ? ` · QR ${selectedMissingReport.qr_tag_ref}` : ""}
                    {selectedMissingReport.reg_id ? ` · Reg ${selectedMissingReport.reg_id}` : ""}
                  </div>
                  <h2 className="font-heading text-[22px] font-bold text-[#132F3B]">
                    {selectedMissingReport.subject_name || "Registered Pilgrim"}
                  </h2>
                </div>
                <span
                  className={`px-3 py-1 rounded-full text-[11px] font-bold uppercase ${
                    selectedMissingReport.status === "CLOSED" || selectedMissingReport.status === "REUNITED"
                      ? "bg-[#D9EEE5] text-[#087F70]"
                      : "bg-[#FCEBE7] text-[#A33327]"
                  }`}
                >
                  {selectedMissingReport.status === "CLOSED" || selectedMissingReport.status === "REUNITED"
                    ? "Case Solved"
                    : selectedMissingReport.status}
                </span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-[13px] text-[#4B5E65]">
                <div>
                  <strong>Age / Language:</strong>{" "}
                  {selectedMissingReport.approx_age != null ? `${selectedMissingReport.approx_age} yrs` : "—"} ·{" "}
                  {selectedMissingReport.preferred_lang}
                </div>
                <div>
                  <strong>Last seen location:</strong> {selectedMissingReport.last_seen_zone}
                </div>
                {selectedMissingReport.clothing_desc && (
                  <div className="sm:col-span-2">
                    <strong>Clothing:</strong> {selectedMissingReport.clothing_desc}
                  </div>
                )}
                {selectedMissingReport.identifying_desc && (
                  <div className="sm:col-span-2">
                    <strong>Identifying marks:</strong> {selectedMissingReport.identifying_desc}
                  </div>
                )}
                {selectedMissingReport.notes && (
                  <div className="sm:col-span-2">
                    <strong>Case &amp; handover log notes:</strong> {selectedMissingReport.notes}
                  </div>
                )}
              </div>

              <div className="bg-[#D9EEE5] rounded-[12px] p-3.5 text-[13px] text-[#132F3B] space-y-1">
                <div className="text-[11px] font-bold uppercase tracking-[0.05em] text-[#087F70]">
                  CONSENT PARENT / GUARDIAN
                </div>
                <div>
                  <strong>{selectedMissingReport.guardian_name || "Registered Guardian"}</strong>
                  {selectedMissingReport.guardian_phone && (
                    <>
                      {" "}
                      ·{" "}
                      <a
                        href={`tel:${selectedMissingReport.guardian_phone}`}
                        className="font-bold text-[#087F70] underline"
                      >
                        {selectedMissingReport.guardian_phone}
                      </a>
                    </>
                  )}
                </div>
                {selectedMissingReport.emergency_contacts?.map((c, idx) => (
                  <div key={idx} className="text-[12px] text-[#4B5E65]">
                    {c.name} ({c.relationship_label}): {c.phone_e164}
                  </div>
                ))}
              </div>

              <div className="bg-white border border-[#DDE3DF] rounded-[12px] p-3.5 space-y-2.5">
                <div className="text-[11px] font-bold uppercase tracking-[0.05em] text-[#087F70]">
                  LAST UPDATED LOCATION MAP
                </div>
                <div className="text-[14px] font-semibold text-[#132F3B]">
                  {selectedMissingReport.last_found_zone ||
                    selectedMissingReport.last_seen_zone ||
                    "Location pending update"}
                </div>
                {typeof selectedMissingReport.last_found_lat === "number" &&
                typeof selectedMissingReport.last_found_lng === "number" ? (
                  <div className="text-[12px] text-[#52646B] tabular-nums">
                    OpenStreetMap: {selectedMissingReport.last_found_lat.toFixed(5)},{" "}
                    {selectedMissingReport.last_found_lng.toFixed(5)}
                    {selectedMissingReport.last_found_at
                      ? ` · Updated ${formatShortTime(selectedMissingReport.last_found_at)}`
                      : ""}
                  </div>
                ) : (
                  <div className="text-[12px] text-[#52646B]">
                    {selectedMissingReport.last_found_zone
                      ? `Showing zone map for ${selectedMissingReport.last_found_zone}`
                      : `Showing last seen zone map (${selectedMissingReport.last_seen_zone})`}
                  </div>
                )}
                {(() => {
                  const mapLat =
                    typeof selectedMissingReport.last_found_lat === "number"
                      ? selectedMissingReport.last_found_lat
                      : fallbackMapCoords?.lat ?? 17.0005;
                  const mapLng =
                    typeof selectedMissingReport.last_found_lng === "number"
                      ? selectedMissingReport.last_found_lng
                      : fallbackMapCoords?.lng ?? 81.7715;
                  return (
                    <LiveOpenStreetMap
                      pilgrimLat={mapLat}
                      pilgrimLng={mapLng}
                      pilgrimLabel={selectedMissingReport.subject_name || "Pilgrim"}
                      pilgrimZone={
                        selectedMissingReport.last_found_zone ||
                        selectedMissingReport.last_seen_zone ||
                        undefined
                      }
                      heightClass="h-56"
                    />
                  );
                })()}
              </div>
            </div>

            {/* Right column: Location update & Close controls when ACTIVE, or Archived Summary when SOLVED */}
            <div className="space-y-4">
              {selectedMissingReport.status !== "CLOSED" && selectedMissingReport.status !== "REUNITED" ? (
                <>
                  <div className="bg-white border border-[#DDE3DF] rounded-[14px] p-4 space-y-3">
                    <h3 className="font-heading text-[17px] font-bold text-[#132F3B]">
                      Update pilgrim location (syncs parent &amp; DB)
                    </h3>
                    <div className="space-y-2">
                      <label className="block text-[12px] font-semibold text-[#4B5E65]">
                        Helpdesk where child / pilgrim is safe
                      </label>
                      <select
                        value={locHelpdeskId}
                        onChange={(e) => setLocHelpdeskId(e.target.value)}
                        className={inputClass}
                      >
                        <option value="">Select helpdesk (optional if using GPS/landmark)</option>
                        {(helpdesksQuery.data ?? []).map((desk) => (
                          <option key={desk.id} value={desk.id}>
                            {desk.name} · {desk.zone}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div className="flex gap-2">
                      <input
                        type="text"
                        value={locLabel}
                        onChange={(e) => setLocLabel(e.target.value)}
                        placeholder="Exact desk / OpenStreetMap zone..."
                        className={inputClass}
                      />
                      <button
                        type="button"
                        onClick={() => void detectStaffBrowserGps()}
                        disabled={locGpsBusy}
                        className="px-3.5 h-11 shrink-0 rounded-[10px] border border-[#D3DBD7] bg-[#F7F8F4] hover:bg-[#D9EEE5] text-[12px] font-semibold text-[#132F3B]"
                      >
                        {locGpsBusy ? "Locating..." : "Use GPS"}
                      </button>
                    </div>

                    <input
                      type="text"
                      value={locNotes}
                      onChange={(e) => setLocNotes(e.target.value)}
                      placeholder="Optional note for guardian (e.g. Child dropped off by finder)..."
                      className={inputClass}
                    />

                    <button
                      type="button"
                      disabled={
                        updateMissingLocationMut.isPending ||
                        (!locHelpdeskId && !locLabel.trim() && locLat == null)
                      }
                      onClick={() => updateMissingLocationMut.mutate()}
                      className="w-full h-11 rounded-[10px] bg-[#087F70] hover:bg-[#06695C] disabled:opacity-50 text-white text-[14px] font-semibold transition"
                    >
                      {updateMissingLocationMut.isPending
                        ? "Updating location..."
                        : "Update pilgrim location & notify parent"}
                    </button>
                  </div>

                  {renderVerifiedCloseSection("MISSING")}
                </>
              ) : (
                <div className="space-y-4">
                  <div className="bg-[#F4FAF7] border border-[#087F70]/25 rounded-[14px] p-5 space-y-2">
                    <div className="text-[11px] font-bold uppercase tracking-[0.06em] text-[#087F70]">
                      ARCHIVED SOLVED CASE REPORT
                    </div>
                    <h3 className="font-heading text-[18px] font-bold text-[#132F3B]">
                      Case Solved
                    </h3>
                    <p className="text-[13px] text-[#4B5E65]">
                      This missing report was closed after parent verification and physical handover. All timestamps, guardian verification records, and location logs remain archived in PostgreSQL for audit review.
                    </p>
                    <div className="text-[12px] text-[#52646B] pt-1">
                      Reported: {formatShortTime(selectedMissingReport.created_at)} · Version {selectedMissingReport.version}
                    </div>
                  </div>

                  {detail && detail.events.length > 0 && (
                    <div className="bg-white border border-[#DDE3DF] rounded-[14px] p-4 space-y-2.5">
                      <h3 className="font-heading text-[16px] font-bold text-[#132F3B]">
                        Linked case timeline ({detail.case_ref})
                      </h3>
                      <ul className="space-y-1.5 text-[13px] text-[#4B5E65]">
                        {detail.events.map((ev) => (
                          <li key={ev.id} className="flex items-start gap-2.5">
                            <span className="font-semibold text-[#132F3B] tabular-nums">
                              {formatShortTime(ev.created_at)}
                            </span>
                            <span>
                              {ev.event_type}
                              {ev.to_state ? ` · ${ev.to_state}` : ""}
                              {ev.reason ? ` — ${ev.reason}` : ""}
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {isOpeningUnlinkedCase && detail ? (
        detail.status === "REUNITED" || detail.status === "CLOSED" ? (
        /* Screen 23 · Reunion confirmed */
        <div className="space-y-5">
          <div className="bg-[#D9EEE5] rounded-[16px] p-6 space-y-4">
            <span className="inline-block bg-white text-[#087F70] text-[11px] font-bold tracking-[0.06em] uppercase px-3 py-1 rounded-lg">
              CASE CLOSED
            </span>
            <h2 className="font-heading text-[26px] font-bold text-[#132F3B]">
              Together again.
            </h2>
            <p className="text-[14px] text-[#4B5E65]">
              {detail.subject_name || "Family member"} was reunited with their verified guardian at {deskName}.
              <br />
              Case {detail.case_ref} · linked found record {detail.found_report_ref}
            </p>
            <div className="flex flex-wrap gap-3 pt-1">
              <Link
                to="/staff"
                className="inline-flex items-center justify-center px-6 h-11 rounded-[12px] bg-[#087F70] hover:bg-[#06695C] text-white text-[14px] font-semibold"
              >
                Return to desk overview
              </Link>
              {isOfficerOrAdmin && (
                <Link
                  to="/staff/audit"
                  className="inline-flex items-center justify-center px-6 h-11 rounded-[12px] bg-white border border-[#D3DBD7] hover:bg-[#F7F8F4] text-[#132F3B] text-[14px] font-semibold"
                >
                  View case audit trail
                </Link>
              )}
            </div>
          </div>

          <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-6 space-y-3">
            <h3 className="font-heading text-[20px] font-bold text-[#132F3B]">
              A clear record of the reunion
            </h3>
            <ul className="space-y-2 text-[14px] text-[#4B5E65]">
              {detail.events.map((ev) => (
                <li key={ev.id} className="flex items-start gap-3">
                  <span className="font-semibold text-[#132F3B] tabular-nums">
                    {formatShortTime(ev.created_at)}
                  </span>
                  <span>
                    {ev.event_type}
                    {ev.to_state ? ` · ${ev.to_state}` : ""}
                    {ev.reason ? ` — ${ev.reason}` : ""}
                  </span>
                </li>
              ))}
            </ul>
          </div>

          <div className="bg-[#D9EEE5] text-[#132F3B] rounded-[12px] px-4 py-3 text-[13px]">
            Public missing summaries and location sharing end when the case closes. Personal data follows the event retention policy.
          </div>
        </div>
      ) : detail.status === "APPROVED" ? (
        /* Screen 22 · Approved handover */
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 items-start">
          <div className="lg:col-span-2 bg-[#D9EEE5] rounded-[16px] p-6 space-y-4">
            <span className="inline-block bg-white text-[#087F70] text-[11px] font-bold tracking-[0.06em] uppercase px-3 py-1 rounded-lg">
              VERIFIED · AWAITING HANDOVER
            </span>
            <h2 className="font-heading text-[26px] leading-[1.2] font-bold text-[#132F3B]">
              {detail.subject_name || "Member"} &amp; guardian can meet at {deskName}.
            </h2>
            <p className="text-[14px] text-[#4B5E65]">
              Case {detail.case_ref} remains open until the physical handover is confirmed and recorded.
            </p>

            {isOfficerOrAdmin ? (
              <div className="space-y-3 pt-1">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <label className="block text-[13px] font-medium text-[#132F3B]">
                      Recipient full name
                    </label>
                    <input
                      type="text"
                      value={recipientName}
                      onChange={(e) => setRecipientName(e.target.value)}
                      placeholder="Enter parent / guardian name"
                      className={inputClass}
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="block text-[13px] font-medium text-[#132F3B]">
                      Relationship
                    </label>
                    <input
                      type="text"
                      value={recipientRel}
                      onChange={(e) => setRecipientRel(e.target.value)}
                      placeholder="Daughter / Guardian"
                      className={inputClass}
                    />
                  </div>
                </div>
                <div className="space-y-1">
                  <label className="block text-[13px] font-medium text-[#132F3B]">
                    Handover notes
                  </label>
                  <input
                    type="text"
                    value={handoverNote}
                    onChange={(e) => setHandoverNote(e.target.value)}
                    placeholder={`Family met in person at ${deskName}`}
                    className={inputClass}
                  />
                </div>
                <button
                  type="button"
                  disabled={recipientName.trim().length < 2 || handoverMut.isPending}
                  onClick={() => handoverMut.mutate()}
                  className="w-full h-12 rounded-[12px] bg-[#087F70] hover:bg-[#06695C] disabled:opacity-60 text-white text-[15px] font-semibold transition"
                >
                  {handoverMut.isPending ? "Recording handover..." : "Confirm handover & close case"}
                </button>
              </div>
            ) : (
              <div className="pt-1">
                {renderVerifiedCloseSection("REUNIFICATION")}
              </div>
            )}
          </div>

          <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-3.5">
            <h3 className="font-heading text-[20px] font-bold text-[#132F3B]">
              Recorded checks
            </h3>
            <ul className="text-[14px] text-[#4B5E65] space-y-1.5">
              <li>Identity reviewed</li>
              <li>Guardian relationship checked</li>
              <li>Consent and safety checked</li>
              <li>Officer approval recorded</li>
            </ul>
            <p className="text-[12px] text-[#52646B]">
              Officer {user?.full_name} · {deskName}
            </p>
            <div className="bg-[#FFF1D9] text-[#5C4110] rounded-[12px] p-3 text-[13px]">
              This confirmation records a physical handover. Do not close a case based only on a message or phone call.
            </div>
          </div>
        </div>
      ) : (
        /* Screen 21 · Officer verification + Screen 31 · Shared case record */
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 items-start">
          <div className="lg:col-span-2 bg-white border border-[#DDE3DF] rounded-[16px] p-6 space-y-4">
            <span className="inline-block bg-[#D9EEE5] text-[#087F70] text-[11px] font-bold tracking-[0.06em] uppercase px-3 py-1 rounded-lg">
              {detail.status === "VERIFICATION_PENDING" ? "OFFICER ACTION" : detail.status}
            </span>

            <h2 className="font-heading text-[22px] font-bold text-[#132F3B]">
              Review completed checks
            </h2>

            <div className="space-y-2.5">
              <div className="bg-[#F7F8F4] rounded-[12px] p-3.5">
                <div className="text-[14px] font-bold text-[#132F3B]">Identity review complete</div>
                <div className="text-[13px] text-[#52646B]">
                  Registration details, photo and in-person account reviewed.
                </div>
              </div>
              <div className="bg-[#F7F8F4] rounded-[12px] p-3.5">
                <div className="text-[14px] font-bold text-[#132F3B]">Guardian relationship verified</div>
                <div className="text-[13px] text-[#52646B]">
                  Guardian identity and corroborating family information reviewed.
                </div>
              </div>
              <div className="bg-[#F7F8F4] rounded-[12px] p-3.5">
                <div className="text-[14px] font-bold text-[#132F3B]">Consent and safety checked</div>
                <div className="text-[13px] text-[#52646B]">
                  Consent confirmed; safeguarding concerns reviewed with officer.
                </div>
              </div>
            </div>

            {isOfficerOrAdmin && detail.status === "VERIFICATION_PENDING" ? (
              <div className="space-y-3 pt-1">
                <div className="space-y-1.5">
                  <label className="block text-[13px] font-medium text-[#132F3B]">
                    Verification method
                  </label>
                  <select
                    value={verMethod}
                    onChange={(e) => setVerMethod(e.target.value)}
                    className={inputClass}
                  >
                    <option value="GOVT_ID_AND_FAMILY_QUESTIONS">Govt ID + Relationship Questions</option>
                    <option value="GUARDIAN_IN_PERSON_AND_QR">In-Person Recognition + Govt ID + QR</option>
                    <option value="POLICE_CORROBORATION">Police Field Corroboration + ID</option>
                  </select>
                </div>

                <div className="space-y-1.5">
                  <label className="block text-[13px] font-medium text-[#132F3B]">
                    Verification notes
                  </label>
                  <input
                    type="text"
                    value={verEvidence}
                    onChange={(e) => setVerEvidence(e.target.value)}
                    placeholder="Identity, relationship and consent reviewed in person."
                    className={inputClass}
                  />
                </div>

                <button
                  type="button"
                  disabled={verifyMut.isPending}
                  onClick={() => verifyMut.mutate("APPROVED")}
                  className="w-full h-12 rounded-[12px] bg-[#087F70] hover:bg-[#06695C] disabled:opacity-60 text-white text-[15px] font-semibold transition"
                >
                  {verifyMut.isPending ? "Approving..." : "Record checks & approve handover"}
                </button>

                <div className="grid grid-cols-2 gap-2.5">
                  <button
                    type="button"
                    disabled={verifyMut.isPending}
                    onClick={() => verifyMut.mutate("MORE_INFO")}
                    className="h-10 rounded-[10px] border border-[#D3DBD7] bg-white hover:bg-[#FFF1D9] text-[#5C4110] text-[13px] font-semibold"
                  >
                    Request more info
                  </button>
                  <button
                    type="button"
                    disabled={verifyMut.isPending}
                    onClick={() => verifyMut.mutate("REJECTED")}
                    className="h-10 rounded-[10px] border border-[#D3DBD7] bg-white hover:bg-[#FCEBE7] text-[#A33327] text-[13px] font-semibold"
                  >
                    Reject &amp; unlink
                  </button>
                </div>
              </div>
            ) : (
              <div className="space-y-3 pt-1">
                {renderVerifiedCloseSection("REUNIFICATION")}
                <div className="flex flex-wrap gap-3">
                  <Link
                    to="/staff/reports"
                    className="px-5 h-11 rounded-[12px] bg-[#087F70] text-white text-[14px] font-semibold inline-flex items-center"
                  >
                    Manage found-person intake
                  </Link>
                  <Link
                    to="/staff"
                    className="px-5 h-11 rounded-[12px] border border-[#D3DBD7] bg-white text-[#132F3B] text-[14px] font-semibold inline-flex items-center"
                  >
                    Return to overview
                  </Link>
                </div>
              </div>
            )}
          </div>

          <div className="space-y-4">
            <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-3">
              <div className="w-16 h-16 rounded-full bg-[#D9EEE5] text-[#087F70] font-heading font-bold text-[20px] flex items-center justify-center">
                {getInitials(detail.subject_name)}
              </div>
              <h3 className="font-heading text-[20px] font-bold text-[#132F3B]">
                {detail.subject_name || "Unregistered Subject"}
              </h3>
              <div className="text-[13px] text-[#52646B] space-y-1">
                <div>Found record: {detail.found_report_ref}</div>
                {detail.missing_report_ref && <div>Missing report: {detail.missing_report_ref}</div>}
                {detail.qr_tag_ref && <div>QR Tag: {detail.qr_tag_ref}</div>}
                {detail.reg_id && <div>Reg ID: {detail.reg_id}</div>}
                {detail.guardian_phone && (
                  <div>
                    Guardian: {detail.guardian_name || "Guardian"} ·{" "}
                    <a href={`tel:${detail.guardian_phone}`} className="font-semibold text-[#087F70] underline">
                      {detail.guardian_phone}
                    </a>
                  </div>
                )}
                {detail.last_found_zone && <div>Found location: {detail.last_found_zone}</div>}
                <div>Desk: {deskName}</div>
              </div>
              <div className="bg-[#FFF1D9] text-[#5C4110] rounded-[12px] p-3 text-[13px]">
                A face match, QR scan or OTP alone is not proof of relationship.
              </div>
              <p className="text-[12px] text-[#52646B]">
                Online authorisation required. Approval and handover are separate audit events.
              </p>
            </div>

            {/* Screen 31 · Shared timeline & notes */}
            <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-3">
              <h3 className="font-heading text-[18px] font-bold text-[#132F3B]">
                One shared timeline
              </h3>
              <ul className="space-y-2 text-[13px] text-[#4B5E65]">
                {detail.events.map((ev) => (
                  <li key={ev.id} className="flex items-start gap-2">
                    <span className="font-semibold text-[#132F3B] tabular-nums">
                      {formatShortTime(ev.created_at)}
                    </span>
                    <span>
                      {ev.event_type}
                      {ev.to_state ? ` → ${ev.to_state}` : ""}
                    </span>
                  </li>
                ))}
              </ul>

              <div className="pt-2 border-t border-[#EAEEEA] space-y-2">
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (noteText.trim()) noteMut.mutate();
                  }}
                  className="flex gap-2"
                >
                  <input
                    type="text"
                    value={noteText}
                    onChange={(e) => setNoteText(e.target.value)}
                    placeholder="Add internal note..."
                    className="flex-1 h-9 px-3 border border-[#D3DBD7] rounded-lg text-xs bg-white"
                  />
                  <button
                    type="submit"
                    className="px-3 h-9 rounded-lg bg-[#132F3B] text-white text-xs font-semibold"
                  >
                    Save
                  </button>
                </form>

                {detail.status === "VERIFICATION_PENDING" && (
                  <div className="space-y-2 pt-1">
                    <input
                      type="text"
                      value={reasonInput}
                      onChange={(e) => setReasonInput(e.target.value)}
                      placeholder="Escalation / unlink reason..."
                      className="w-full h-9 px-3 border border-[#D3DBD7] rounded-lg text-xs bg-white"
                    />
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={reasonInput.length < 5}
                        onClick={() => escalateMut.mutate()}
                        className="flex-1 h-8 rounded-lg bg-[#FFF1D9] text-[#5C4110] text-xs font-semibold disabled:opacity-50"
                      >
                        Escalate
                      </button>
                      {isOfficerOrAdmin && (
                        <button
                          type="button"
                          disabled={reasonInput.length < 5}
                          onClick={() => unlinkMut.mutate()}
                          className="flex-1 h-8 rounded-lg bg-[#FCEBE7] text-[#A33327] text-xs font-semibold disabled:opacity-50"
                        >
                          Unlink case
                        </button>
                      )}
                    </div>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )) : null}
    </div>
  );
}
