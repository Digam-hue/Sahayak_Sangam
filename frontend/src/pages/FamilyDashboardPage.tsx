import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import { ApiClientError, fetchPublicHelpdesks } from "../api/client";
import {
  addCoGuardian,
  addEmergencyContact,
  claimQrTag,
  deleteEmergencyContact,
  FamilyItem,
  fetchMyFamilies,
  MemberItem,
  replaceQrTag,
  reportTagLost,
  updateFamilyMember,
} from "../api/qrFamily";
import { compressImageFileToBase64 } from "../utils/imageResize";
import {
  createFamilyMissingWithClaim,
  FamilyFoundCandidate,
  previewFamilyFoundMatches,
} from "../api/matching";
import { listFamilyCases } from "../api/cases";
import { listFamilyMissingReports, updateFamilyMissingReport } from "../api/reports";
import { LiveOpenStreetMap } from "../components/LiveOpenStreetMap";
import { PhotoConsentCaptureView } from "../components/PhotoConsentCaptureView";
import {
  AttentionNotice,
  Eyebrow,
  MintNotice,
  MobileSubtitle,
  MobileTitle,
  SurfaceCard,
  mobileInputClass,
  primaryTealBtnClass,
  secondaryWhiteBtnClass,
  urgentRedBtnClass,
} from "../components/MobileUI";
import { QrScannerInput } from "../components/QrScannerInput";
import { SafeDirectionsView } from "../components/SafeDirectionsView";
import { useAuth } from "../features/auth/AuthContext";
import {
  Coordinates,
  WalkingDirectionsResult,
  fetchWalkingDirectionsOSM,
  formatDistance,
  formatDuration,
  getBrowserCoordinates,
} from "../utils/openStreetMap";

type FamilyView =
  | "DASHBOARD"
  | "ADD_MEMBER"
  | "PHOTO_CONSENT"
  | "MEMBER_DETAIL"
  | "REPORT_MISSING"
  | "CASE_TIMELINE"
  | "DIRECTIONS"
  | "MANAGE_FAMILY";

interface FamilyDashboardPageProps {
  startInAddMode?: boolean;
}

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "SS";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

function getFirstName(name: string): string {
  return name.trim().split(/\s+/)[0] || name;
}

function formatBandCode(ref?: string | null): string {
  if (!ref) return "NO BAND";
  return ref.replace(/-/g, " · ");
}

function formatLangLabel(code?: string): string {
  if (code === "te") return "Telugu";
  if (code === "hi") return "Hindi";
  if (code === "en") return "English";
  return code || "English";
}

function toLangCode(input: string): string {
  const normalized = input.trim().toLowerCase();
  if (normalized.startsWith("te") || normalized.includes("తెలుగు")) return "te";
  if (normalized.startsWith("hi") || normalized.includes("हिन्दी")) return "hi";
  return "en";
}

function formatShortTime(iso?: string | null): string {
  if (!iso) return "10:25";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "10:25";
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });
}

function generateRequestId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(36).slice(2, 11)}`;
}

function parseLastSeenAtInput(raw: string): string | undefined {
  const text = raw.trim();
  if (!text) return undefined;
  const match = text.match(/(\d{1,2}):(\d{2})(?:\s*(AM|PM))?/i);
  if (!match) return undefined;
  let hours = Number(match[1]);
  const mins = Number(match[2]);
  const meridiem = match[3]?.toUpperCase();
  if (meridiem === "PM" && hours < 12) hours += 12;
  if (meridiem === "AM" && hours === 12) hours = 0;
  if (hours < 0 || hours > 23 || mins < 0 || mins > 59) return undefined;
  const dt = new Date();
  dt.setHours(hours, mins, 0, 0);
  return dt.toISOString();
}

export function FamilyDashboardPage({ startInAddMode = false }: FamilyDashboardPageProps) {
  const { user, logout } = useAuth();
  const queryClient = useQueryClient();

  const [view, setView] = useState<FamilyView>(startInAddMode ? "ADD_MEMBER" : "DASHBOARD");
  const [selectedMemberId, setSelectedMemberId] = useState<string | null>(null);
  const [pickMissingTarget, setPickMissingTarget] = useState(false);

  const familiesQuery = useQuery({
    queryKey: ["my-families"],
    queryFn: fetchMyFamilies,
  });

  const missingReportsQuery = useQuery({
    queryKey: ["family-missing-reports"],
    queryFn: listFamilyMissingReports,
    refetchInterval: 10000,
  });

  const familyCasesQuery = useQuery({
    queryKey: ["family-cases"],
    queryFn: listFamilyCases,
    refetchInterval: 10000,
  });

  const helpdesksQuery = useQuery({
    queryKey: ["public-helpdesks"],
    queryFn: () => fetchPublicHelpdesks(),
  });

  // Add member form (Screen 05 + 16)
  const [scannedTokenOrRef, setScannedTokenOrRef] = useState("");
  const [memberName, setMemberName] = useState("");
  const [memberAge, setMemberAge] = useState("");
  const [memberLanguage, setMemberLanguage] = useState("Telugu");
  const [memberRel, setMemberRel] = useState("Family member");
  const [memberClothing, setMemberClothing] = useState("");
  const [photoConsentGranted, setPhotoConsentGranted] = useState(false);
  const [selectedPhotoName, setSelectedPhotoName] = useState<string | null>(null);
  const [selectedPhotoBase64, setSelectedPhotoBase64] = useState<string | null>(null);
  const memberPhotoUpdateRef = useRef<HTMLInputElement | null>(null);
  const [formError, setFormError] = useState<string | null>(null);

  // Wristband replace / lost (Screen 06)
  const [showLostSheet, setShowLostSheet] = useState(false);
  const [replaceTagInput, setReplaceTagInput] = useState("");
  const [statusNote, setStatusNote] = useState<string | null>(null);

  // Report missing form (Screen 07)
  const [lastSeenZone, setLastSeenZone] = useState("");
  const [lastSeenTimeNote, setLastSeenTimeNote] = useState("Today, 10:20 AM");
  const [reportClothingNotes, setReportClothingNotes] = useState("");
  const [previewCandidates, setPreviewCandidates] = useState<FamilyFoundCandidate[] | null>(null);
  const [selectedFoundId, setSelectedFoundId] = useState<string | undefined>(undefined);
  const [activeReportId, setActiveReportId] = useState<string | null>(null);

  // Emergency contacts & co-guardians
  const [contactName, setContactName] = useState("");
  const [contactPhone, setContactPhone] = useState("");
  const [contactRel, setContactRel] = useState("");
  const [coName, setCoName] = useState("");
  const [coPhone, setCoPhone] = useState("");
  const [coRel, setCoRel] = useState("Spouse");

  // Live OpenStreetMap guardian coordinates + OSRM walking directions
  const [guardianCoords, setGuardianCoords] = useState<Coordinates | null>(null);
  const [walkingRoute, setWalkingRoute] = useState<WalkingDirectionsResult | null>(null);
  const [routeLoading, setRouteLoading] = useState(false);
  const [routeError, setRouteError] = useState<string | null>(null);

  const families: FamilyItem[] = familiesQuery.data ?? [];
  const activeFamily = families[0];
  const allMembers: MemberItem[] = families.flatMap((f) => f.members);
  const selectedMember =
    allMembers.find((m) => m.id === selectedMemberId) ?? allMembers[0] ?? null;

  const missingReports = missingReportsQuery.data ?? [];
  const familyCases = familyCasesQuery.data ?? [];
  const activeReport =
    missingReports.find((r) => r.id === activeReportId) ??
    missingReports.find((r) => r.status !== "CLOSED" && r.status !== "REUNITED") ??
    missingReports[0] ??
    null;
  const activeCase =
    familyCases.find((c) => c.missing_report_id === activeReport?.id) ??
    familyCases[0] ??
    null;
  const primaryHelpdesk = helpdesksQuery.data?.[0];

  async function refreshGuardianDirections(targetLat: number, targetLng: number) {
    setRouteLoading(true);
    setRouteError(null);
    try {
      const coords = await getBrowserCoordinates();
      setGuardianCoords(coords);
      const route = await fetchWalkingDirectionsOSM(coords.lat, coords.lng, targetLat, targetLng);
      setWalkingRoute(route);
      if (!route) {
        setRouteError("Direct pin shown on OpenStreetMap. Walking path service is temporarily unavailable.");
      }
    } catch (err) {
      setRouteError(
        err instanceof Error
          ? `${err.message} Showing pilgrim's scanned OpenStreetMap location.`
          : "Enable location access to calculate walking directions to your family member.",
      );
    } finally {
      setRouteLoading(false);
    }
  }

  useEffect(() => {
    if (view !== "CASE_TIMELINE") return;
    if (typeof activeReport?.last_found_lat !== "number" || typeof activeReport?.last_found_lng !== "number") {
      return;
    }
    void refreshGuardianDirections(activeReport.last_found_lat, activeReport.last_found_lng);
  }, [view, activeReport?.id, activeReport?.last_found_lat, activeReport?.last_found_lng]);

  const claimMutation = useMutation({
    mutationFn: claimQrTag,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["my-families"] });
      setScannedTokenOrRef("");
      setMemberName("");
      setMemberAge("");
      setMemberClothing("");
      setPhotoConsentGranted(false);
      setSelectedPhotoName(null);
      setSelectedPhotoBase64(null);
      setFormError(null);
      setView("DASHBOARD");
    },
    onError: (err) => {
      setFormError(err instanceof ApiClientError ? err.message : "Could not save family member");
    },
  });

  const replaceMutation = useMutation({
    mutationFn: replaceQrTag,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["my-families"] });
      setReplaceTagInput("");
      setShowLostSheet(false);
      setFormError(null);
      setStatusNote("New wristband assigned. Previous wristband deactivated.");
    },
    onError: (err) => {
      setFormError(err instanceof ApiClientError ? err.message : "Wristband replacement failed");
    },
  });

  const lostMutation = useMutation({
    mutationFn: reportTagLost,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["my-families"] });
      setShowLostSheet(false);
      setFormError(null);
      setStatusNote("Wristband marked as lost. Visit any helpdesk or scan a new tag to replace it.");
    },
    onError: (err) => {
      setFormError(err instanceof ApiClientError ? err.message : "Could not mark wristband lost");
    },
  });

  const previewMutation = useMutation({
    mutationFn: previewFamilyFoundMatches,
    onSuccess: (data) => setPreviewCandidates(data),
  });

  const reportMissingMutation = useMutation({
    mutationFn: createFamilyMissingWithClaim,
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ["my-families"] });
      queryClient.invalidateQueries({ queryKey: ["family-missing-reports"] });
      queryClient.invalidateQueries({ queryKey: ["family-cases"] });
      setActiveReportId(created.missing_report.id);
      setLastSeenZone("");
      setReportClothingNotes("");
      setPreviewCandidates(null);
      setSelectedFoundId(undefined);
      setFormError(null);
      setView("CASE_TIMELINE");
    },
    onError: (err) => {
      setFormError(err instanceof ApiClientError ? err.message : "Could not submit missing report");
    },
  });

  const updateMissingMutation = useMutation({
    mutationFn: ({
      reportId,
      payload,
    }: {
      reportId: string;
      payload: {
        last_seen_zone?: string;
        last_seen_at?: string;
        clothing_desc?: string;
        notes?: string;
      };
    }) => updateFamilyMissingReport(reportId, payload),
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ["my-families"] });
      queryClient.invalidateQueries({ queryKey: ["family-missing-reports"] });
      queryClient.invalidateQueries({ queryKey: ["family-cases"] });
      setActiveReportId(updated.id);
      setLastSeenZone("");
      setReportClothingNotes("");
      setFormError(null);
      setView("CASE_TIMELINE");
    },
    onError: (err) => {
      setFormError(err instanceof ApiClientError ? err.message : "Could not update missing report");
    },
  });

  const addContactMutation = useMutation({
    mutationFn: ({
      familyId,
      payload,
    }: {
      familyId: string;
      payload: { name: string; phone: string; relationship_label: string };
    }) => addEmergencyContact(familyId, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["my-families"] });
      setContactName("");
      setContactPhone("");
      setContactRel("");
    },
  });

  const deleteContactMutation = useMutation({
    mutationFn: ({ familyId, contactId }: { familyId: string; contactId: string }) =>
      deleteEmergencyContact(familyId, contactId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["my-families"] }),
  });

  const addCoGuardianMutation = useMutation({
    mutationFn: ({
      familyId,
      payload,
    }: {
      familyId: string;
      payload: { phone: string; full_name: string; relationship_label: string; can_manage: boolean };
    }) => addCoGuardian(familyId, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["my-families"] });
      setCoName("");
      setCoPhone("");
    },
  });

  const openMemberDetail = (member: MemberItem) => {
    setSelectedMemberId(member.id);
    setShowLostSheet(false);
    setStatusNote(null);
    setFormError(null);
    setView("MEMBER_DETAIL");
  };

  const openReportMissingFor = (member: MemberItem) => {
    const existing = missingReports.find(
      (r) => r.member_id === member.id && r.status !== "CLOSED" && r.status !== "REUNITED"
    );
    setSelectedMemberId(member.id);
    setPickMissingTarget(false);
    setActiveReportId(existing?.id ?? null);
    setLastSeenZone(existing?.last_seen_zone ?? "");
    setReportClothingNotes(existing?.clothing_desc || member.event_clothing || member.identifying_desc || "");
    setPreviewCandidates(null);
    setSelectedFoundId(undefined);
    setFormError(null);
    setView("REPORT_MISSING");
  };

  const handleAddMemberSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    const trimmedRef = scannedTokenOrRef.trim();
    if (!trimmedRef) {
      setFormError("Please scan or enter an unassigned QR wristband code first.");
      return;
    }
    const isRef = /^[A-Z0-9]+-(?:P\d+-)?\d+$/i.test(trimmedRef);
    const langCode = toLangCode(memberLanguage);
    claimMutation.mutate({
      token: isRef ? undefined : trimmedRef,
      printable_ref: isRef ? trimmedRef : undefined,
      family_id: activeFamily?.id,
      preferred_lang: langCode,
      consent_accepted: true,
      member: {
        full_name: memberName,
        approx_age: memberAge ? Number(memberAge) : undefined,
        preferred_lang: langCode,
        relationship_to_guardian: memberRel || "Family member",
        event_clothing: memberClothing || undefined,
        photo_base64: selectedPhotoBase64 || undefined,
      },
    });
  };

  const handleReplaceSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedMember) return;
    const trimmed = replaceTagInput.trim();
    const isRef = /^[A-Z0-9]+-(?:P\d+-)?\d+$/i.test(trimmed);
    replaceMutation.mutate({
      member_id: selectedMember.id,
      new_token: isRef ? undefined : trimmed,
      new_printable_ref: isRef ? trimmed : undefined,
    });
  };

  // Screen 16 · Optional face consent
  if (view === "PHOTO_CONSENT") {
    return (
      <PhotoConsentCaptureView
        onCaptured={(dataUrl, fileLabel) => {
          setSelectedPhotoBase64(dataUrl);
          setSelectedPhotoName(fileLabel);
          setPhotoConsentGranted(true);
          setView("ADD_MEMBER");
        }}
        onSkip={() => {
          setPhotoConsentGranted(false);
          setSelectedPhotoName(null);
          setSelectedPhotoBase64(null);
          setView("ADD_MEMBER");
        }}
      />
    );
  }

  // Screen 05 · Add family member
  if (view === "ADD_MEMBER") {
    return (
      <div className="space-y-5">
        <div className="space-y-2">
          <Eyebrow>FAMILY REGISTRATION</Eyebrow>
          <MobileTitle>Who’s joining you?</MobileTitle>
          <MobileSubtitle>
            Only authorised staff can view sensitive details.
          </MobileSubtitle>
        </div>

        {formError && (
          <div role="alert" className="bg-[#FCEBE7] text-[#A33327] text-sm rounded-[12px] p-3.5">
            {formError}
          </div>
        )}

        {!scannedTokenOrRef ? (
          <SurfaceCard className="space-y-3">
            <p className="text-[13px] font-semibold text-[#132F3B]">
              1. Scan or enter an unassigned wristband QR
            </p>
            <QrScannerInput
              onDetected={(val) => {
                setScannedTokenOrRef(val);
                setFormError(null);
              }}
              submitLabel="Use wristband"
              placeholder="Wristband ref (e.g. IND-001)"
            />
          </SurfaceCard>
        ) : (
          <div className="bg-[#D9EEE5] rounded-[12px] px-4 py-3 flex items-center justify-between text-[13px] text-[#132F3B]">
            <span>
              Wristband: <strong className="font-mono text-[#087F70]">{scannedTokenOrRef}</strong>
            </span>
            <button
              type="button"
              onClick={() => setScannedTokenOrRef("")}
              className="text-[#087F70] font-semibold underline"
            >
              Change
            </button>
          </div>
        )}

        <form onSubmit={handleAddMemberSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <label htmlFor="member-full-name" className="block text-[14px] font-medium text-[#132F3B]">
              Full name
            </label>
            <input
              id="member-full-name"
              type="text"
              required
              value={memberName}
              onChange={(e) => setMemberName(e.target.value)}
              placeholder="Lakshmi Rao"
              className={mobileInputClass}
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <label htmlFor="member-age" className="block text-[14px] font-medium text-[#132F3B]">
                Age
              </label>
              <input
                id="member-age"
                type="number"
                min={0}
                max={120}
                value={memberAge}
                onChange={(e) => setMemberAge(e.target.value)}
                placeholder="68"
                className={mobileInputClass}
              />
            </div>
            <div className="space-y-1.5">
              <label htmlFor="member-lang" className="block text-[14px] font-medium text-[#132F3B]">
                Language
              </label>
              <input
                id="member-lang"
                type="text"
                value={memberLanguage}
                onChange={(e) => setMemberLanguage(e.target.value)}
                placeholder="Telugu"
                className={mobileInputClass}
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3">
            <div className="space-y-1.5">
              <label htmlFor="member-desc" className="block text-[14px] font-medium text-[#132F3B]">
                Helpful description
              </label>
              <input
                id="member-desc"
                type="text"
                value={memberClothing}
                onChange={(e) => setMemberClothing(e.target.value)}
                placeholder="Blue sari, glasses"
                className={mobileInputClass}
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="member-rel" className="block text-[14px] font-medium text-[#132F3B]">
                Relationship
              </label>
              <input
                id="member-rel"
                type="text"
                required
                value={memberRel}
                onChange={(e) => setMemberRel(e.target.value)}
                placeholder="Child / Elderly pilgrim / Spouse"
                className={mobileInputClass}
              />
            </div>
          </div>

          <div className="bg-[#D9EEE5] rounded-[16px] p-5 space-y-3">
            <h2 className="font-heading text-[18px] font-bold text-[#132F3B]">
              Optional photo identification
            </h2>
            <p className="text-[13px] leading-[1.48] text-[#4B5E65]">
              I consent to using a photo to help authorised staff identify this family member if separated.
            </p>
            {photoConsentGranted && (
              <div className="flex items-center gap-3">
                {selectedPhotoBase64 && (
                  <img
                    src={selectedPhotoBase64}
                    alt="Consented preview"
                    className="w-12 h-12 rounded-[8px] object-cover border border-white shadow-sm"
                  />
                )}
                <p className="text-[12px] font-semibold text-[#087F70]">
                  Consent recorded{selectedPhotoName ? ` · ${selectedPhotoName}` : ""}
                </p>
              </div>
            )}
            <button
              type="button"
              onClick={() => setView("PHOTO_CONSENT")}
              className={secondaryWhiteBtnClass}
            >
              {photoConsentGranted ? "Update consented photo" : "Add consented photo"}
            </button>
          </div>

          <button
            type="submit"
            disabled={claimMutation.isPending}
            className={primaryTealBtnClass}
          >
            {claimMutation.isPending ? "Saving..." : "Save member & assign wristband"}
          </button>
        </form>

        <div className="flex items-center justify-between text-[12px] text-[#52646B]">
          <span>For a child, consent must come from their guardian.</span>
          <button
            type="button"
            onClick={() => setView("DASHBOARD")}
            className="text-[#087F70] font-semibold hover:underline shrink-0 ml-2"
          >
            Back
          </button>
        </div>
      </div>
    );
  }

  // Screen 06 · Wristband details
  if (view === "MEMBER_DETAIL" && selectedMember) {
    const firstName = getFirstName(selectedMember.full_name);
    const isLost = selectedMember.active_tag_status === "LOST";
    const hasTag = Boolean(selectedMember.active_tag_ref);

    return (
      <div className="space-y-5">
        <div className="space-y-2">
          <Eyebrow>REGISTERED MEMBER</Eyebrow>
          <MobileTitle>{firstName}’s wristband</MobileTitle>
          <MobileSubtitle>Keep the band on throughout your visit.</MobileSubtitle>
        </div>

        {formError && (
          <div role="alert" className="bg-[#FCEBE7] text-[#A33327] text-sm rounded-[12px] p-3.5">
            {formError}
          </div>
        )}
        {statusNote && <MintNotice>{statusNote}</MintNotice>}

        <div className="bg-[#D9EEE5] rounded-[16px] p-5 space-y-3">
          <div className="font-heading text-[32px] font-bold tracking-tight text-[#087F70]">
            {formatBandCode(selectedMember.active_tag_ref)}
          </div>
          <span className="inline-block bg-white/80 text-[#087F70] text-[12px] font-semibold px-3 py-1 rounded-full">
            {isLost ? "Marked lost" : hasTag ? "Assigned & active" : "Needs wristband"}
          </span>
          <p className="text-[14px] leading-[1.5] text-[#4B5E65]">
            Keep the printed QR wristband on {firstName}. Its code contains a random reference, not personal details.
          </p>
          <p className="text-[11px] font-semibold tracking-[0.04em] uppercase text-[#52646B]">
            PUBLIC SCAN SAFE · REFERENCE ONLY
          </p>
        </div>

        <SurfaceCard className="space-y-1.5">
          <h2 className="font-heading text-[20px] font-bold text-[#132F3B]">
            {selectedMember.full_name}
            {selectedMember.approx_age != null ? ` · ${selectedMember.approx_age} years` : ""}
          </h2>
          <p className="text-[14px] text-[#4B5E65]">Guardian: {user?.full_name || "Registered guardian"}</p>
          <p className="text-[14px] text-[#4B5E65]">
            Language: {formatLangLabel(selectedMember.preferred_lang)}
          </p>
          <p className="text-[14px] text-[#4B5E65]">
            Description: {selectedMember.event_clothing || selectedMember.identifying_desc || "Not specified"}
          </p>
          <div className="pt-2 flex flex-wrap items-center gap-3">
            {selectedMember.photo_base64 && (
              <img
                src={selectedMember.photo_base64}
                alt={selectedMember.full_name}
                className="w-16 h-16 rounded-[10px] object-cover border border-[#DDE3DF]"
              />
            )}
            <input
              ref={memberPhotoUpdateRef}
              type="file"
              accept="image/*"
              className="hidden"
              onChange={async (e) => {
                const file = e.target.files?.[0];
                if (!file) return;
                try {
                  const { dataUrl } = await compressImageFileToBase64(file, 640);
                  await updateFamilyMember(selectedMember.id, { photo_base64: dataUrl });
                  queryClient.invalidateQueries({ queryKey: ["my-families"] });
                  setStatusNote("Photo saved and image embedding updated in database.");
                } catch (err) {
                  setFormError(err instanceof Error ? err.message : "Could not upload photo.");
                } finally {
                  e.target.value = "";
                }
              }}
            />
            <button
              type="button"
              onClick={() => memberPhotoUpdateRef.current?.click()}
              className="px-3.5 h-9 rounded-[10px] border border-[#D3DBD7] bg-white hover:bg-[#F7F8F4] text-[12px] font-semibold text-[#132F3B]"
            >
              {selectedMember.has_photo ? "Update saved photo" : "Add face photo (for matching)"}
            </button>
          </div>
        </SurfaceCard>

        {showLostSheet && (
          <SurfaceCard className="space-y-3 border-[#A33327]/30">
            <h3 className="font-heading text-[16px] font-bold text-[#132F3B]">
              Replace or deactivate wristband
            </h3>
            {hasTag && !isLost && (
              <button
                type="button"
                disabled={lostMutation.isPending}
                onClick={() =>
                  lostMutation.mutate({
                    member_id: selectedMember.id,
                    reason: "Reported lost or damaged by guardian",
                  })
                }
                className={urgentRedBtnClass}
              >
                {lostMutation.isPending ? "Deactivating..." : "Deactivate lost wristband"}
              </button>
            )}
            <form onSubmit={handleReplaceSubmit} className="space-y-2.5">
              <label className="block text-[13px] font-medium text-[#132F3B]">
                Or enter new wristband reference / token
              </label>
              <input
                type="text"
                required
                value={replaceTagInput}
                onChange={(e) => setReplaceTagInput(e.target.value)}
                placeholder="IND-002"
                className={mobileInputClass}
              />
              <button
                type="submit"
                disabled={replaceMutation.isPending}
                className={primaryTealBtnClass}
              >
                {replaceMutation.isPending ? "Assigning..." : "Assign replacement wristband"}
              </button>
            </form>
          </SurfaceCard>
        )}

        <div className="space-y-3">
          <button
            type="button"
            onClick={() => openReportMissingFor(selectedMember)}
            className={urgentRedBtnClass}
          >
            Report {firstName} missing
          </button>
          <button
            type="button"
            onClick={() => setShowLostSheet((v) => !v)}
            className={secondaryWhiteBtnClass}
          >
            Lost or damaged wristband
          </button>
        </div>

        <div className="flex items-center justify-between text-[12px] text-[#52646B]">
          <span>A replacement deactivates the previous wristband.</span>
          <button
            type="button"
            onClick={() => setView("DASHBOARD")}
            className="text-[#087F70] font-semibold hover:underline shrink-0 ml-2"
          >
            Back
          </button>
        </div>
      </div>
    );
  }

  // Screen 07 · Missing report
  if (view === "REPORT_MISSING" && selectedMember) {
    const firstName = getFirstName(selectedMember.full_name);
    const existingActiveReport = missingReports.find(
      (r) =>
        r.member_id === selectedMember.id &&
        r.status !== "CLOSED" &&
        r.status !== "REUNITED"
    );
    const submittingMissing =
      reportMissingMutation.isPending || updateMissingMutation.isPending;

    return (
      <div className="space-y-5">
        <div className="space-y-2">
          <Eyebrow>{existingActiveReport ? `UPDATE REPORT · ${existingActiveReport.report_ref}` : "REPORT MISSING"}</Eyebrow>
          <MobileTitle>
            Let’s get help
            <br />
            for {firstName}.
          </MobileTitle>
          <MobileSubtitle>
            Staff across all connected helpdesks will see this report.
          </MobileSubtitle>
        </div>

        {formError && (
          <div role="alert" className="bg-[#FCEBE7] text-[#A33327] text-sm rounded-[12px] p-3.5">
            {formError}
          </div>
        )}

        <form
          onSubmit={(e) => {
            e.preventDefault();
            setFormError(null);
            const trimmedZone = lastSeenZone.trim();
            if (trimmedZone.length < 2) {
              setFormError("Please enter where they were last seen (at least 2 characters).");
              return;
            }
            const trimmedClothing = reportClothingNotes.trim();
            const trimmedTime = lastSeenTimeNote.trim();
            const parsedAt = parseLastSeenAtInput(trimmedTime);
            const combinedNotes = [
              trimmedTime ? `Time: ${trimmedTime}` : "",
              trimmedClothing ? `Details: ${trimmedClothing}` : "",
            ]
              .filter(Boolean)
              .join(" · ");

            if (existingActiveReport) {
              updateMissingMutation.mutate({
                reportId: existingActiveReport.id,
                payload: {
                  last_seen_zone: trimmedZone,
                  last_seen_at: parsedAt,
                  clothing_desc: trimmedClothing || undefined,
                  notes: combinedNotes || undefined,
                },
              });
              return;
            }

            reportMissingMutation.mutate({
              member_id: selectedMember.id,
              last_seen_zone: trimmedZone,
              last_seen_at: parsedAt,
              clothing_desc: trimmedClothing || undefined,
              notes: combinedNotes || undefined,
              selected_found_report_id: selectedFoundId,
              client_request_id: generateRequestId(),
            });
          }}
          className="space-y-4"
        >
          <div className="space-y-1.5">
            <label htmlFor="last-seen-at" className="block text-[14px] font-medium text-[#132F3B]">
              Last seen at
            </label>
            <input
              id="last-seen-at"
              type="text"
              required
              minLength={2}
              value={lastSeenZone}
              onChange={(e) => setLastSeenZone(e.target.value)}
              placeholder="Pushkar Ghat · Entrance B"
              className={mobileInputClass}
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="last-seen-time" className="block text-[14px] font-medium text-[#132F3B]">
              Last seen time
            </label>
            <input
              id="last-seen-time"
              type="text"
              value={lastSeenTimeNote}
              onChange={(e) => setLastSeenTimeNote(e.target.value)}
              placeholder="Today, 10:20 AM"
              className={mobileInputClass}
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="missing-clothing" className="block text-[14px] font-medium text-[#132F3B]">
              Clothing &amp; identifying details
            </label>
            <input
              id="missing-clothing"
              type="text"
              value={reportClothingNotes}
              onChange={(e) => setReportClothingNotes(e.target.value)}
              placeholder="Yellow T-shirt, blue shorts"
              className={mobileInputClass}
            />
          </div>

          {lastSeenZone.trim().length > 1 && (
            <div>
              <button
                type="button"
                disabled={previewMutation.isPending}
                onClick={() =>
                  previewMutation.mutate({
                    member_id: selectedMember.id,
                    last_seen_zone: lastSeenZone,
                  })
                }
                className="text-[13px] font-semibold text-[#087F70] hover:underline"
              >
                {previewMutation.isPending
                  ? "Checking helpdesk found reports..."
                  : "Check if staff already recorded a match"}
              </button>
            </div>
          )}

          {previewCandidates && (
            <SurfaceCard className="space-y-2">
              <div className="text-[13px] font-semibold text-[#132F3B]">
                {previewCandidates.length > 0
                  ? "Possible helpdesk records found:"
                  : "No matching found reports yet — submit alert below."}
              </div>
              {previewCandidates.map((cand) => (
                <label
                  key={cand.found_report_id}
                  className="flex items-start gap-2.5 text-[13px] text-[#4B5E65] p-2 rounded-lg hover:bg-[#F7F8F4] cursor-pointer"
                >
                  <input
                    type="radio"
                    name="found-cand"
                    checked={selectedFoundId === cand.found_report_id}
                    onChange={() => setSelectedFoundId(cand.found_report_id)}
                    className="mt-1"
                  />
                  <span>
                    <strong className="text-[#132F3B]">{cand.report_ref}</strong> at {cand.helpdesk_name} ({cand.found_zone}) · {cand.score}%
                  </span>
                </label>
              ))}
            </SurfaceCard>
          )}

          <MintNotice>
            Only an approved missing-person summary can be shown to public finders. Your number and location remain private.
          </MintNotice>

          <div className="space-y-3 pt-1">
            <button
              type="submit"
              disabled={submittingMissing}
              className={urgentRedBtnClass}
            >
              {submittingMissing
                ? "Submitting..."
                : existingActiveReport
                  ? "Update missing report"
                  : "Submit missing report"}
            </button>
            <button
              type="button"
              onClick={() => setView("DASHBOARD")}
              className={secondaryWhiteBtnClass}
            >
              Back to family
            </button>
          </div>
        </form>

        <p className="text-[12px] text-[#52646B]">
          Stay at a safe meeting point. Contact a staffed desk for urgent help.
        </p>
      </div>
    );
  }

  // Screen 09 · Safe meeting directions
  if (view === "DIRECTIONS") {
    return (
      <SafeDirectionsView
        deskName={activeCase?.current_helpdesk_name || primaryHelpdesk?.name || "Desk 04"}
        deskZone={activeCase?.current_helpdesk_zone || primaryHelpdesk?.zone || "Kotilingala Ghat"}
        locationDesc={primaryHelpdesk?.location_desc || "Gate 3"}
        caseRef={activeCase?.case_ref || activeReport?.report_ref}
        backLabel="Back to case updates"
        onBack={() => setView("CASE_TIMELINE")}
      />
    );
  }

  // Screen 08 · Case timeline
  if (view === "CASE_TIMELINE") {
    const caseCode = activeCase?.case_ref || activeReport?.report_ref || "SS-ACTIVE";
    const subjectLabel = activeReport?.subject_name || selectedMember?.full_name || "Family member";
    const deskLabel = activeCase
      ? `${activeCase.current_helpdesk_name}`
      : primaryHelpdesk?.name || "Desk 04 · Kotilingala";
    const deskBadge = activeCase ? "AT A STAFFED HELPDESK" : "SHARED WITH HELPDESKS";

    const updates: Array<{ time: string; label: string }> = [];
    if (activeReport?.last_found_zone && activeReport.last_found_at) {
      updates.push({
        time: formatShortTime(activeReport.last_found_at),
        label: `QR wristband scanned near ${activeReport.last_found_zone}`,
      });
    }
    if (activeCase) {
      updates.push({
        time: formatShortTime(activeCase.updated_at),
        label:
          activeCase.status === "REUNITED"
            ? "Reunification completed with officer checks"
            : activeCase.status === "APPROVED"
              ? "Officer approved handover at helpdesk"
              : "Staff recorded a possible match / custody",
      });
    }
    if (activeReport) {
      updates.push({
        time: formatShortTime(activeReport.created_at),
        label: `Missing report shared with desks (${activeReport.last_seen_zone})`,
      });
    }
    if (updates.length === 0) {
      updates.push({
        time: formatShortTime(new Date().toISOString()),
        label: "Missing report shared with connected desks",
      });
    }

    const hasScannedCoords =
      typeof activeReport?.last_found_lat === "number" &&
      typeof activeReport?.last_found_lng === "number";
    const isCaseClosed =
      activeReport?.status === "CLOSED" ||
      activeReport?.status === "REUNITED" ||
      activeCase?.status === "CLOSED" ||
      activeCase?.status === "REUNITED";

    return (
      <div className="space-y-5">
        <div className="space-y-2">
          <Eyebrow>
            CASE {caseCode} · {isCaseClosed ? "CLOSED · REUNITED" : hasScannedCoords || activeReport?.last_found_zone ? "LOCATION UPDATED" : "ACTIVE"}
          </Eyebrow>
          <MobileTitle>
            {isCaseClosed
              ? "Together again."
              : hasScannedCoords || activeReport?.last_found_zone
                ? "Pilgrim location updated."
                : "Help is on the way."}
          </MobileTitle>
          <MobileSubtitle>
            {subjectLabel} · {activeReport ? `Status: ${activeReport.status}` : "Missing report received"}
          </MobileSubtitle>
        </div>

        {!hasScannedCoords && activeReport?.last_found_zone && (
          <SurfaceCard className="space-y-2 border-[#087F70]/25 bg-[#D9EEE5]">
            <div className="text-[11px] font-bold uppercase tracking-[0.06em] text-[#087F70]">
              LATEST STAFF / HELPDESK LOCATION
            </div>
            <h2 className="font-heading text-[20px] font-bold text-[#132F3B]">
              {activeReport.last_found_zone}
            </h2>
            {activeReport.last_found_at && (
              <p className="text-[12px] text-[#4B5E65]">
                Updated at {formatShortTime(activeReport.last_found_at)}
              </p>
            )}
          </SurfaceCard>
        )}

        {hasScannedCoords && activeReport?.last_found_lat != null && activeReport.last_found_lng != null && (
          <SurfaceCard className="space-y-3.5 border-[#A33327]/25 bg-[#FFF9F8]">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="text-[11px] font-bold uppercase tracking-[0.06em] text-[#A33327]">
                  LIVE OPENSTREETMAP LOCATION
                </div>
                <h2 className="font-heading text-[20px] font-bold text-[#132F3B]">
                  {activeReport.last_found_zone || "Scanned wristband location"}
                </h2>
                <p className="text-[12px] text-[#4B5E65] tabular-nums">
                  Coordinates: {activeReport.last_found_lat.toFixed(5)},{" "}
                  {activeReport.last_found_lng.toFixed(5)}
                  {activeReport.last_found_at
                    ? ` · Scanned ${formatShortTime(activeReport.last_found_at)}`
                    : ""}
                </p>
              </div>
              <span className="shrink-0 rounded-full bg-[#FCEBE7] px-3 py-1 text-[11px] font-bold uppercase text-[#A33327]">
                MISSED · FOUND
              </span>
            </div>

            <LiveOpenStreetMap
              pilgrimLat={activeReport.last_found_lat}
              pilgrimLng={activeReport.last_found_lng}
              pilgrimLabel={subjectLabel}
              pilgrimZone={activeReport.last_found_zone || undefined}
              guardianLat={guardianCoords?.lat ?? null}
              guardianLng={guardianCoords?.lng ?? null}
              routeCoordinates={walkingRoute?.coordinates ?? null}
              heightClass="h-60"
            />

            {routeLoading && (
              <p className="text-[13px] text-[#4B5E65]">
                Calculating walking directions from your current location via OpenStreetMap...
              </p>
            )}

            {routeError && (
              <div className="rounded-[12px] bg-[#FFF1D9] p-3 text-[12px] text-[#5C4110]">
                {routeError}
              </div>
            )}

            {walkingRoute && (
              <div className="space-y-2 rounded-[14px] border border-[#DCE5E2] bg-white p-3.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[12px] font-bold uppercase tracking-[0.05em] text-[#087F70]">
                    WALKING DIRECTIONS TO PILGRIM
                  </span>
                  <span className="text-[13px] font-bold text-[#132F3B]">
                    {formatDistance(walkingRoute.distanceMeters)} ·{" "}
                    {formatDuration(walkingRoute.durationSeconds)}
                  </span>
                </div>
                {walkingRoute.steps.length > 0 && (
                  <ol className="space-y-1.5 pl-4 text-[13px] text-[#4B5E65] list-decimal">
                    {walkingRoute.steps.slice(0, 6).map((step, index) => (
                      <li key={index}>
                        <span className="text-[#132F3B] font-medium">{step.instruction}</span>
                        {step.distanceMeters > 0 ? ` (${formatDistance(step.distanceMeters)})` : ""}
                      </li>
                    ))}
                  </ol>
                )}
              </div>
            )}

            <button
              type="button"
              onClick={() =>
                void refreshGuardianDirections(
                  activeReport.last_found_lat!,
                  activeReport.last_found_lng!,
                )
              }
              className={secondaryWhiteBtnClass}
            >
              Refresh my location &amp; walking route
            </button>
          </SurfaceCard>
        )}

        <div className="bg-[#D9EEE5] rounded-[16px] p-5 space-y-3">
          <span className="inline-block bg-white text-[#087F70] text-[11px] font-bold tracking-[0.05em] uppercase px-3 py-1.5 rounded-lg">
            {deskBadge}
          </span>
          <h2 className="font-heading text-[22px] font-bold text-[#132F3B]">
            {deskLabel}
          </h2>
          <p className="text-[14px] leading-[1.5] text-[#4B5E65]">
            {activeCase
              ? `Recorded at ${formatShortTime(activeCase.updated_at)} by authorised staff. Identity checks are in progress.`
              : "Connected helpdesks have received your report and are watching for sightings."}
          </p>
          <button
            type="button"
            onClick={() => setView("DIRECTIONS")}
            className={primaryTealBtnClass}
          >
            Directions to {deskLabel.split("·")[0].trim()}
          </button>
        </div>

        <SurfaceCard className="space-y-3">
          <h2 className="font-heading text-[20px] font-bold text-[#132F3B]">
            Your case updates
          </h2>
          <ul className="space-y-2 text-[14px] text-[#4B5E65]">
            {updates.map((u, idx) => (
              <li key={idx} className="flex items-start gap-2.5">
                <span className="font-semibold text-[#132F3B] tabular-nums">{u.time}</span>
                <span aria-hidden="true">·</span>
                <span>{u.label}</span>
              </li>
            ))}
          </ul>
        </SurfaceCard>

        <AttentionNotice>
          A scan is a recorded sighting, not live tracking. Times show when the event was recorded.
        </AttentionNotice>

        <button
          type="button"
          onClick={() => setView("DASHBOARD")}
          className={secondaryWhiteBtnClass}
        >
          View family
        </button>
      </div>
    );
  }

  // Secondary management sheet for emergency contacts & co-guardians
  if (view === "MANAGE_FAMILY" && activeFamily) {
    return (
      <div className="space-y-5">
        <div className="space-y-2">
          <Eyebrow>FAMILY SETTINGS · {activeFamily.family_ref}</Eyebrow>
          <MobileTitle>Contacts &amp; co-guardians</MobileTitle>
          <MobileSubtitle>
            Staff use these verified contacts during reunification checks.
          </MobileSubtitle>
        </div>

        <SurfaceCard className="space-y-3">
          <h2 className="font-heading text-[18px] font-bold text-[#132F3B]">
            Emergency contacts
          </h2>
          {activeFamily.emergency_contacts.map((c) => (
            <div
              key={c.id}
              className="flex items-center justify-between text-sm border-b border-[#EAEEEA] pb-2"
            >
              <div>
                <div className="font-semibold text-[#132F3B]">{c.name}</div>
                <div className="text-xs text-[#52646B]">
                  {c.relationship_label} · {c.phone_e164}
                </div>
              </div>
              <button
                type="button"
                aria-label={`Remove ${c.name}`}
                onClick={() =>
                  deleteContactMutation.mutate({ familyId: activeFamily.id, contactId: c.id })
                }
                className="p-2 text-[#52646B] hover:text-[#A33327]"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            </div>
          ))}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              addContactMutation.mutate({
                familyId: activeFamily.id,
                payload: {
                  name: contactName,
                  phone: contactPhone,
                  relationship_label: contactRel,
                },
              });
            }}
            className="space-y-2.5 pt-2"
          >
            <input
              type="text"
              required
              value={contactName}
              onChange={(e) => setContactName(e.target.value)}
              placeholder="Contact name"
              className={mobileInputClass}
            />
            <div className="grid grid-cols-2 gap-2.5">
              <input
                type="tel"
                required
                value={contactPhone}
                onChange={(e) => setContactPhone(e.target.value)}
                placeholder="+91 98..."
                className={mobileInputClass}
              />
              <input
                type="text"
                required
                value={contactRel}
                onChange={(e) => setContactRel(e.target.value)}
                placeholder="Relation"
                className={mobileInputClass}
              />
            </div>
            <button type="submit" className={primaryTealBtnClass}>
              Save contact
            </button>
          </form>
        </SurfaceCard>

        <SurfaceCard className="space-y-3">
          <h2 className="font-heading text-[18px] font-bold text-[#132F3B]">
            Co-guardians
          </h2>
          {activeFamily.guardians.map((g) => (
            <div key={g.id} className="text-sm border-b border-[#EAEEEA] pb-2">
              <div className="font-semibold text-[#132F3B]">
                {g.full_name}{" "}
                <span className="text-xs font-normal text-[#087F70]">({g.guardian_role})</span>
              </div>
              <div className="text-xs text-[#52646B]">{g.phone_e164}</div>
            </div>
          ))}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              addCoGuardianMutation.mutate({
                familyId: activeFamily.id,
                payload: {
                  phone: coPhone,
                  full_name: coName,
                  relationship_label: coRel,
                  can_manage: true,
                },
              });
            }}
            className="space-y-2.5 pt-2"
          >
            <input
              type="text"
              required
              value={coName}
              onChange={(e) => setCoName(e.target.value)}
              placeholder="Co-guardian full name"
              className={mobileInputClass}
            />
            <div className="grid grid-cols-2 gap-2.5">
              <input
                type="tel"
                required
                value={coPhone}
                onChange={(e) => setCoPhone(e.target.value)}
                placeholder="+91 98..."
                className={mobileInputClass}
              />
              <input
                type="text"
                required
                value={coRel}
                onChange={(e) => setCoRel(e.target.value)}
                placeholder="Spouse / Relative"
                className={mobileInputClass}
              />
            </div>
            <button type="submit" className={secondaryWhiteBtnClass}>
              Authorize co-guardian
            </button>
          </form>
        </SurfaceCard>

        <button
          type="button"
          onClick={() => setView("DASHBOARD")}
          className={secondaryWhiteBtnClass}
        >
          Back to family
        </button>
      </div>
    );
  }

  // Screen 04 · My family (Default Dashboard)
  return (
    <div className="space-y-5">
      <div className="space-y-2">
        <Eyebrow>GUARDIAN DASHBOARD</Eyebrow>
        <MobileTitle>
          Your family,
          <br />
          in one place.
        </MobileTitle>
        <MobileSubtitle>
          {allMembers.length} {allMembers.length === 1 ? "member" : "members"} registered · updated just now
        </MobileSubtitle>
      </div>

      {(activeReport || activeCase) && (
        <button
          type="button"
          onClick={() => setView("CASE_TIMELINE")}
          className={`w-full text-left rounded-[14px] p-4 transition flex items-center justify-between gap-3 ${
            activeReport?.status === "CLOSED" || activeReport?.status === "REUNITED"
              ? "bg-[#D9EEE5] hover:bg-[#CCE7DC]"
              : activeReport?.last_found_zone
                ? "bg-[#FCEBE7] hover:bg-[#F8DED8]"
                : "bg-[#D9EEE5] hover:bg-[#CCE7DC]"
          }`}
        >
          <div>
            <div
              className={`text-[11px] font-bold tracking-[0.05em] uppercase ${
                activeReport?.status === "CLOSED" || activeReport?.status === "REUNITED"
                  ? "text-[#087F70]"
                  : activeReport?.last_found_zone
                    ? "text-[#A33327]"
                    : "text-[#087F70]"
              }`}
            >
              {activeReport?.status === "CLOSED" || activeReport?.status === "REUNITED"
                ? `REUNITED · CASE CLOSED (${activeReport.report_ref})`
                : activeReport?.last_found_zone
                  ? `LOCATION UPDATED · ${activeReport.last_found_zone}`
                  : `ACTIVE CASE ${activeCase?.case_ref || activeReport?.report_ref}`}
            </div>
            <div className="text-[14px] font-semibold text-[#132F3B]">
              {activeReport?.status === "CLOSED" || activeReport?.status === "REUNITED"
                ? "View completed reunion summary"
                : activeReport?.last_found_lat != null
                  ? "Open OpenStreetMap & walking directions"
                  : activeReport?.last_found_zone
                    ? "View helpdesk location & updates"
                    : "View case timeline & helpdesk updates"}
            </div>
          </div>
          <span
            className={`font-bold text-sm shrink-0 ${
              activeReport?.status === "CLOSED" || activeReport?.status === "REUNITED"
                ? "text-[#087F70]"
                : activeReport?.last_found_zone
                  ? "text-[#A33327]"
                  : "text-[#087F70]"
            }`}
          >
            Open →
          </span>
        </button>
      )}

      {familiesQuery.isLoading && (
        <SurfaceCard className="text-sm text-[#4B5E65]">
          Loading your family members...
        </SurfaceCard>
      )}

      {familiesQuery.isSuccess && allMembers.length === 0 && (
        <SurfaceCard className="space-y-2">
          <h2 className="font-heading text-[18px] font-bold text-[#132F3B]">
            No family members registered yet
          </h2>
          <p className="text-[14px] text-[#4B5E65]">
            Tap <strong>Add a family member</strong> below to scan a QR wristband and add someone to your family group.
          </p>
        </SurfaceCard>
      )}

      <div className="space-y-4">
        {allMembers.map((member) => {
          const memberMissingReport = missingReports.find(
            (r) => r.member_id === member.id && r.status !== "CLOSED" && r.status !== "REUNITED"
          );
          const isMissing = Boolean(memberMissingReport);
          return (
            <SurfaceCard key={member.id} className="space-y-3.5">
              <div className="flex items-center gap-3.5">
                <div className="w-12 h-12 rounded-full bg-[#D9EEE5] text-[#087F70] font-heading font-bold text-[16px] flex items-center justify-center shrink-0">
                  {getInitials(member.full_name)}
                </div>
                <div className="min-w-0">
                  <h2 className="font-heading text-[18px] font-bold text-[#132F3B] truncate">
                    {member.full_name}
                  </h2>
                  <p className="text-[14px] text-[#4B5E65] truncate">
                    {member.approx_age != null ? `${member.approx_age} years · ` : ""}
                    {member.relationship_to_guardian}
                  </p>
                </div>
              </div>

              <div className="space-y-2">
                {isMissing ? (
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="inline-block bg-[#FCEBE7] text-[#A33327] text-[13px] font-semibold px-3.5 py-2 rounded-[10px]">
                      {memberMissingReport?.last_found_zone
                        ? `Missed · Scanned at ${memberMissingReport.last_found_zone}`
                        : "Missing reported"}
                    </span>
                    {memberMissingReport?.last_found_lat != null && (
                      <button
                        type="button"
                        onClick={() => {
                          setActiveReportId(memberMissingReport.id);
                          setSelectedMemberId(member.id);
                          setView("CASE_TIMELINE");
                        }}
                        className="inline-block bg-[#087F70] text-white text-[13px] font-semibold px-3.5 py-2 rounded-[10px]"
                      >
                        Map &amp; directions
                      </button>
                    )}
                  </div>
                ) : member.active_tag_ref && member.active_tag_status !== "LOST" ? (
                  <span className="inline-block bg-[#D9EEE5] text-[#087F70] text-[13px] font-semibold px-3.5 py-2 rounded-[10px]">
                    QR active
                  </span>
                ) : (
                  <span className="inline-block bg-[#FFF1D9] text-[#5C4110] text-[13px] font-semibold px-3.5 py-2 rounded-[10px]">
                    Wristband inactive
                  </span>
                )}
              </div>

              <button
                type="button"
                onClick={() => openMemberDetail(member)}
                className={secondaryWhiteBtnClass}
              >
                View member
              </button>
            </SurfaceCard>
          );
        })}
      </div>

      <div className="space-y-3 pt-1">
        <button
          type="button"
          onClick={() => {
            setFormError(null);
            setView("ADD_MEMBER");
          }}
          className={secondaryWhiteBtnClass}
        >
          Add a family member
        </button>

        {allMembers.length > 0 && (
          <button
            type="button"
            onClick={() => {
              if (allMembers.length === 1) {
                openReportMissingFor(allMembers[0]);
              } else {
                setPickMissingTarget((v) => !v);
              }
            }}
            className={urgentRedBtnClass}
          >
            Report someone missing
          </button>
        )}

        {pickMissingTarget && allMembers.length > 0 && (
          <SurfaceCard className="space-y-2.5 border-[#A33327]/40">
            <div className="text-[14px] font-bold text-[#132F3B]">
              Who is missing?
            </div>
            <div className="space-y-2">
              {allMembers.map((m) => {
                const alreadyMissing = missingReports.some(
                  (r) => r.member_id === m.id && r.status !== "CLOSED" && r.status !== "REUNITED"
                );
                return (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => openReportMissingFor(m)}
                    className="w-full text-left px-3.5 py-2.5 rounded-[10px] border border-[#DDE3DF] hover:bg-[#FCEBE7] text-[14px] font-semibold text-[#132F3B] flex items-center justify-between"
                  >
                    <span>{m.full_name}</span>
                    <span className="text-[#A33327] text-xs">
                      {alreadyMissing ? "Update report →" : "Report →"}
                    </span>
                  </button>
                );
              })}
            </div>
          </SurfaceCard>
        )}
      </div>

      <p className="text-[12px] text-[#52646B]">
        Visit a helpdesk to collect or replace a wristband.
      </p>

      <div className="pt-2 border-t border-[#E4E9E5] flex items-center justify-between text-[12px] text-[#52646B]">
        {activeFamily ? (
          <button
            type="button"
            onClick={() => setView("MANAGE_FAMILY")}
            className="hover:text-[#087F70] font-medium"
          >
            Contacts &amp; co-guardians ({activeFamily.family_ref})
          </button>
        ) : (
          <span>Signed in as {user?.phone_e164}</span>
        )}
        <button
          type="button"
          onClick={() => logout()}
          className="hover:text-[#A33327] font-medium"
        >
          Sign out
        </button>
      </div>
    </div>
  );
}
