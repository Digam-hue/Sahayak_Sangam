import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ApiClientError, fetchPublicHelpdesks, requestGuardianOtp, verifyGuardianOtp } from "../api/client";
import {
  MissedPilgrimDetails,
  TagScanLocationResponse,
  claimQrTag,
  generateMissingReportFromQr,
  getMissedPilgrimDetails,
  reportMissedTagLocation,
  scanPublicTag,
} from "../api/qrFamily";
import { PublicFoundTipItem, submitPublicFoundTip } from "../api/reports";
import { LiveOpenStreetMap } from "../components/LiveOpenStreetMap";
import { PhotoConsentCaptureView } from "../components/PhotoConsentCaptureView";
import {
  Eyebrow,
  MintNotice,
  MintPill,
  MobileSubtitle,
  MobileTitle,
  SurfaceCard,
  mobileInputClass,
  primaryTealBtnClass,
  secondaryWhiteBtnClass,
} from "../components/MobileUI";
import { SafeDirectionsView } from "../components/SafeDirectionsView";
import { useAuth } from "../features/auth/AuthContext";
import {
  getAutoLocationWithFallback,
  getBrowserCoordinates,
  reverseGeocodeOSM,
} from "../utils/openStreetMap";

export function TagLandingPage() {
  const { token = "" } = useParams<{ token: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { user, applyAuthResponse } = useAuth();

  const scanQuery = useQuery({
    queryKey: ["public-tag-scan", token, user?.id],
    queryFn: () => scanPublicTag(token),
    enabled: Boolean(token),
  });

  const helpdesksQuery = useQuery({
    queryKey: ["public-helpdesks"],
    queryFn: () => fetchPublicHelpdesks(),
  });
  const primaryDesk = helpdesksQuery.data?.[0];

  // Screen 11 -> 14 / 09 state for PUBLIC tag scans
  const [landmark, setLandmark] = useState("");
  const [submittedTip, setSubmittedTip] = useState<PublicFoundTipItem | null>(null);
  const [showDirections, setShowDirections] = useState(false);

  // Missed pilgrim scan details & OpenStreetMap live location capture
  const [missedDetails, setMissedDetails] = useState<MissedPilgrimDetails | null>(null);
  const [detailsLoading, setDetailsLoading] = useState(false);
  const [locationResult, setLocationResult] = useState<TagScanLocationResponse | null>(null);
  const [locationStatus, setLocationStatus] = useState<"IDLE" | "LOCATING" | "SAVED" | "ERROR">("IDLE");
  const [locationError, setLocationError] = useState<string | null>(null);
  const autoReportedTokenRef = useRef<string | null>(null);

  // Generate missing report when scanned pilgrim is currently SAFE / Active
  const [genZone, setGenZone] = useState("");
  const [genLat, setGenLat] = useState<number | null>(null);
  const [genLng, setGenLng] = useState<number | null>(null);
  const [genNote, setGenNote] = useState("");
  const [genGpsBusy, setGenGpsBusy] = useState(false);
  const [genMissingBusy, setGenMissingBusy] = useState(false);
  const [genCreatedRef, setGenCreatedRef] = useState<string | null>(null);

  // UNASSIGNED tag claim state (02 -> 03 -> 05 -> 16)
  const [phone, setPhone] = useState("");
  const [otpCode, setOtpCode] = useState("");
  const [otpSent, setOtpSent] = useState(false);
  const [fullName, setFullName] = useState("");
  const [approxAge, setApproxAge] = useState("");
  const [preferredLang, setPreferredLang] = useState("Telugu");
  const [relationship, setRelationship] = useState("Family member");
  const [clothing, setClothing] = useState("");
  const [showPhotoConsent, setShowPhotoConsent] = useState(false);
  const [photoConsent, setPhotoConsent] = useState(false);
  const [photoBase64, setPhotoBase64] = useState<string | null>(null);
  const [photoLabel, setPhotoLabel] = useState<string | null>(null);
  const [claimError, setClaimError] = useState<string | null>(null);

  const tipMutation = useMutation({
    mutationFn: (payload: { observed_zone: string; description: string }) =>
      submitPublicFoundTip(payload),
    onSuccess: (res) => {
      setSubmittedTip(res);
      setClaimError(null);
    },
    onError: (err) => {
      setClaimError(err instanceof ApiClientError ? err.message : "Could not share sighting");
    },
  });

  const claimMutation = useMutation({
    mutationFn: claimQrTag,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["my-families"] });
      navigate("/family");
    },
    onError: (err) => {
      setClaimError(err instanceof ApiClientError ? err.message : "Failed to save member");
    },
  });

  async function captureAndReportLocation() {
    if (!token) return;
    setLocationStatus("LOCATING");
    setLocationError(null);
    try {
      const detected = await getAutoLocationWithFallback(primaryDesk?.zone);
      const saved = await reportMissedTagLocation(token, {
        lat: detected.lat,
        lng: detected.lng,
        location_label: detected.label,
      });
      setLocationResult(saved);
      setLocationStatus("SAVED");
      void queryClient.invalidateQueries({ queryKey: ["public-tag-scan", token] });
      void queryClient.invalidateQueries({ queryKey: ["staff-missing-reports"] });
      void queryClient.invalidateQueries({ queryKey: ["family-missing-reports"] });
    } catch (err) {
      setLocationStatus("ERROR");
      setLocationError(
        err instanceof Error
          ? err.message
          : "Could not save scanned location automatically.",
      );
    }
  }

  async function handleLoadMissedDetails() {
    if (!token) return;
    setDetailsLoading(true);
    setClaimError(null);
    try {
      const details = await getMissedPilgrimDetails(token);
      setMissedDetails(details);
    } catch (err) {
      setClaimError(err instanceof ApiClientError ? err.message : "Could not load missed pilgrim details");
    } finally {
      setDetailsLoading(false);
    }
  }

  useEffect(() => {
    const scanData = scanQuery.data;
    if (!scanData) return;
    if (scanData.pilgrim_status !== "MISSED") return;
    if (scanData.viewer_scope !== "PUBLIC" && scanData.viewer_scope !== "STAFF") return;
    if (autoReportedTokenRef.current === token) return;
    autoReportedTokenRef.current = token;
    void handleLoadMissedDetails();
    void captureAndReportLocation();
  }, [scanQuery.data, token]);

  if (scanQuery.isLoading) {
    return (
      <SurfaceCard className="text-sm text-[#4B5E65]">
        Checking wristband status...
      </SurfaceCard>
    );
  }

  if (scanQuery.isError || !scanQuery.data) {
    return (
      <div className="space-y-4">
        <Eyebrow>WRISTBAND CHECK</Eyebrow>
        <MobileTitle>Unable to read wristband</MobileTitle>
        <SurfaceCard className="bg-[#FCEBE7] border-[#A33327]/20 text-[#A33327] text-sm">
          We could not verify this QR code right now. Please take the person to a staffed helpdesk.
        </SurfaceCard>
        <Link to="/helpdesks" className={primaryTealBtnClass}>
          Find nearest helpdesk
        </Link>
      </div>
    );
  }

  const data = scanQuery.data;

  if (showDirections) {
    return (
      <SafeDirectionsView
        deskName={primaryDesk?.name || "Desk 04"}
        deskZone={primaryDesk?.zone || "Kotilingala Ghat"}
        locationDesc={primaryDesk?.location_desc || "Gate 3"}
        backLabel="Back"
        onBack={() => setShowDirections(false)}
      />
    );
  }

  if (data.viewer_scope === "UNAVAILABLE") {
    return (
      <div className="space-y-5">
        <div className="space-y-2">
          <Eyebrow>WRISTBAND INACTIVE</Eyebrow>
          <MobileTitle>Tag not active</MobileTitle>
          <MobileSubtitle>{data.guidance_message}</MobileSubtitle>
        </div>

        <SurfaceCard className="space-y-2">
          <h2 className="font-heading text-[18px] font-bold text-[#132F3B]">
            Bring them to a helpdesk
          </h2>
          <p className="text-[14px] text-[#4B5E65]">
            Staff can assist even if a wristband has been deactivated or replaced.
          </p>
        </SurfaceCard>

        <button
          type="button"
          onClick={() => setShowDirections(true)}
          className={primaryTealBtnClass}
        >
          Directions to nearest helpdesk
        </button>
      </div>
    );
  }

  // Screen 14 confirmation after public finder shares sighting on Screen 11
  if (submittedTip) {
    const deskName = primaryDesk?.name || "Desk 04";
    const deskShort = deskName.split("·")[0].trim();
    return (
      <div className="space-y-5">
        <div className="space-y-2.5">
          <Eyebrow>REPORT RECEIVED</Eyebrow>
          <div>
            <MintPill>SHARED WITH HELPDESKS</MintPill>
          </div>
          <MobileTitle>
            Thank you.
            <br />
            Staff can take it
            <br />
            from here.
          </MobileTitle>
          <MobileSubtitle>
            Your sighting has been recorded ({submittedTip.tip_ref}).
          </MobileSubtitle>
        </div>

        <div className="bg-[#D9EEE5] rounded-[16px] p-5 space-y-2">
          <h2 className="font-heading text-[20px] font-bold text-[#132F3B]">
            Stay with the person
          </h2>
          <p className="text-[14px] leading-[1.52] text-[#4B5E65]">
            Head to {deskName} if it is safe to do so. Staff will check their identity and contact the guardian.
          </p>
        </div>

        <div className="space-y-3">
          <button
            type="button"
            onClick={() => setShowDirections(true)}
            className={primaryTealBtnClass}
          >
            Directions to {deskShort}
          </button>
          <Link to="/" className={secondaryWhiteBtnClass}>
            Return home
          </Link>
        </div>

        <p className="text-[12px] text-[#52646B]">
          Please wait for staff verification before any handover.
        </p>
      </div>
    );
  }

  const isMissed = data.pilgrim_status === "MISSED";
  const effectiveRegId = data.reg_id || data.printable_ref || "Unassigned";
  const effectivePilgrimName =
    data.member?.full_name ||
    data.pilgrim_name ||
    missedDetails?.full_name ||
    (isMissed ? "Missing Pilgrim (Tap details below)" : "Registered Pilgrim");

  async function detectZoneForNewMissing() {
    setGenGpsBusy(true);
    setClaimError(null);
    try {
      const coords = await getBrowserCoordinates();
      setGenLat(coords.lat);
      setGenLng(coords.lng);
      const osmPlace = await reverseGeocodeOSM(coords.lat, coords.lng);
      setGenZone(osmPlace?.label || `GPS: ${coords.lat.toFixed(5)}, ${coords.lng.toFixed(5)}`);
    } catch (err) {
      setClaimError(err instanceof Error ? err.message : "Could not detect GPS location.");
    } finally {
      setGenGpsBusy(false);
    }
  }

  async function handleGenerateMissingReport(e: React.FormEvent) {
    e.preventDefault();
    if (!token) return;
    setGenMissingBusy(true);
    setClaimError(null);
    try {
      let lat = genLat;
      let lng = genLng;
      let label = genZone.trim();
      if (!label && lat == null && lng == null) {
        const detected = await getAutoLocationWithFallback(primaryDesk?.zone);
        lat = detected.lat;
        lng = detected.lng;
        label = detected.label;
      }
      const created = await generateMissingReportFromQr(token, {
        lat,
        lng,
        location_label: label || undefined,
        notes: genNote.trim() || undefined,
      });
      setGenCreatedRef(created.report_ref);
      setGenNote("");
      await queryClient.invalidateQueries({ queryKey: ["public-tag-scan", token] });
      await queryClient.invalidateQueries({ queryKey: ["staff-missing-reports"] });
      await queryClient.invalidateQueries({ queryKey: ["family-missing-reports"] });
    } catch (err) {
      setClaimError(
        err instanceof ApiClientError ? err.message : "Could not generate missing report"
      );
    } finally {
      setGenMissingBusy(false);
    }
  }

  function renderSafeGenerateMissingSection() {
    if (isMissed) return null;
    return (
      <SurfaceCard className="space-y-3 border-[#A33327]/20 bg-[#FFF9F8]">
        <div className="flex items-center justify-between gap-2">
          <div>
            <div className="text-[11px] font-bold uppercase tracking-[0.06em] text-[#087F70]">
              NO MISSING REPORT · STATUS ACTIVE
            </div>
            <h2 className="font-heading text-[18px] font-bold text-[#132F3B]">
              Separated pilgrim? Generate missing report
            </h2>
          </div>
          <span className="shrink-0 rounded-full bg-[#D9EEE5] px-3 py-1 text-[11px] font-bold uppercase text-[#087F70]">
            ACTIVE / SAFE
          </span>
        </div>
        <p className="text-[13px] text-[#4B5E65]">
          If this pilgrim is lost or separated and no report exists yet, create a missing report below to notify their consent parent and update family status immediately.
        </p>
        {genCreatedRef && (
          <div className="rounded-[12px] bg-[#D9EEE5] p-3 text-[13px] text-[#087F70] font-semibold">
            Missing report {genCreatedRef} created and consent parent notified.
          </div>
        )}
        <form onSubmit={handleGenerateMissingReport} className="space-y-2.5">
          <div className="flex gap-2">
            <input
              type="text"
              value={genZone}
              onChange={(e) => setGenZone(e.target.value)}
              placeholder="Current landmark / ghat (optional if GPS used)"
              className={mobileInputClass}
            />
            <button
              type="button"
              onClick={() => void detectZoneForNewMissing()}
              disabled={genGpsBusy}
              className="px-3.5 min-h-[48px] shrink-0 rounded-[12px] border border-[#D3DBD7] bg-white hover:bg-[#F7F8F4] text-[13px] font-semibold text-[#132F3B]"
            >
              {genGpsBusy ? "Locating..." : "Use GPS"}
            </button>
          </div>
          <input
            type="text"
            value={genNote}
            onChange={(e) => setGenNote(e.target.value)}
            placeholder="Optional note (e.g. Found alone near Gate 2)"
            className={mobileInputClass}
          />
          <button
            type="submit"
            disabled={genMissingBusy}
            className="w-full min-h-[48px] rounded-[12px] bg-[#A33327] hover:bg-[#89281E] disabled:opacity-60 text-white text-[14px] font-semibold transition"
          >
            {genMissingBusy ? "Creating report & notifying parent..." : "Generate missing report & notify parent"}
          </button>
        </form>
      </SurfaceCard>
    );
  }

  function renderMissedPilgrimTools() {
    if (!isMissed) return null;
    const foundLat = locationResult?.last_found_lat ?? missedDetails?.last_found_lat ?? null;
    const foundLng = locationResult?.last_found_lng ?? missedDetails?.last_found_lng ?? null;
    const foundZone =
      locationResult?.last_found_zone ??
      missedDetails?.last_found_zone ??
      (data.active_missing_report?.last_found_zone as string | undefined) ??
      null;
    const guardianPhone = missedDetails?.guardian_phone ?? data.guardian_phone ?? null;
    const guardianName = missedDetails?.guardian_name ?? data.guardian_name ?? null;
    const contacts = missedDetails?.emergency_contacts ?? data.emergency_contacts ?? [];

    return (
      <div className="space-y-4">
        <SurfaceCard className="space-y-3.5 border-[#A33327]/25 bg-[#FFF9F8]">
          <div className="flex items-center justify-between gap-2">
            <div>
              <div className="text-[11px] font-bold uppercase tracking-[0.06em] text-[#A33327]">
                MISSED PILGRIM · GUARDIAN &amp; LOCATION
              </div>
              <h2 className="font-heading text-[18px] font-bold text-[#132F3B]">
                Live Leaflet OpenStreetMap &amp; contact
              </h2>
            </div>
            <span className="shrink-0 rounded-full bg-[#FCEBE7] px-3 py-1 text-[11px] font-bold uppercase text-[#A33327]">
              MISSED
            </span>
          </div>

          {(guardianPhone || contacts.length > 0) && (
            <div className="rounded-[12px] bg-[#D9EEE5] p-3.5 space-y-1.5 text-[14px] text-[#132F3B]">
              <div className="text-[11px] font-bold uppercase tracking-[0.05em] text-[#087F70]">
                PARENT / GUARDIAN CONTACT
              </div>
              {guardianPhone && (
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span>
                    <strong>{guardianName || "Registered Guardian"}</strong>:{" "}
                    <a
                      href={`tel:${guardianPhone}`}
                      className="font-bold text-[#087F70] underline"
                    >
                      {guardianPhone}
                    </a>
                  </span>
                </div>
              )}
              {contacts.map((c) => (
                <div key={c.id} className="text-[13px] text-[#4B5E65]">
                  {c.name} ({c.relationship_label}):{" "}
                  <a href={`tel:${c.phone_e164}`} className="font-semibold text-[#132F3B] underline">
                    {c.phone_e164}
                  </a>
                </div>
              ))}
            </div>
          )}

          {locationStatus === "LOCATING" && (
            <p className="text-[13px] text-[#4B5E65]">
              Capturing your GPS &amp; OpenStreetMap location and notifying the consent parent...
            </p>
          )}

          {foundZone && (
            <div className="rounded-[12px] bg-white border border-[#DCE5E2] p-3 text-[13px] text-[#132F3B]">
              <strong className="text-[#087F70]">
                {locationStatus === "SAVED"
                  ? "Consent parent notified · Live found location saved:"
                  : "Latest recorded found location:"}
              </strong>{" "}
              {foundZone}
              {typeof foundLat === "number" && typeof foundLng === "number" && (
                <div className="mt-1 text-[12px] text-[#4B5E65] tabular-nums">
                  OpenStreetMap coords: {foundLat.toFixed(5)}, {foundLng.toFixed(5)}
                </div>
              )}
            </div>
          )}

          {typeof foundLat === "number" && typeof foundLng === "number" && (
            <LiveOpenStreetMap
              pilgrimLat={foundLat}
              pilgrimLng={foundLng}
              pilgrimLabel={effectivePilgrimName}
              pilgrimZone={foundZone || undefined}
              heightClass="h-56"
            />
          )}

          {locationStatus === "ERROR" && locationError && (
            <div className="rounded-[12px] bg-[#FCEBE7] p-3 text-[13px] text-[#A33327]">
              {locationError}
            </div>
          )}

          <button
            type="button"
            onClick={() => void captureAndReportLocation()}
            disabled={locationStatus === "LOCATING"}
            className={primaryTealBtnClass}
          >
            {locationStatus === "LOCATING"
              ? "Detecting & saving live location..."
              : "Refresh live GPS / OpenStreetMap location"}
          </button>

          <button
            type="button"
            onClick={() => void handleLoadMissedDetails()}
            disabled={detailsLoading}
            className={secondaryWhiteBtnClass}
          >
            {detailsLoading
              ? "Loading pilgrim details..."
              : missedDetails
                ? "Refresh missed pilgrim details"
                : "Get missed pilgrim details"}
          </button>

          {missedDetails && (
            <div className="space-y-2 rounded-[14px] border border-[#DCE5E2] bg-white p-4 text-[14px] text-[#132F3B]">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-[0.05em] text-[#087F70]">
                  Case {missedDetails.report_ref}
                </span>
                <span className="text-xs font-semibold text-[#52646B]">
                  Reg ID: {missedDetails.reg_id || missedDetails.printable_ref}
                </span>
              </div>
              <div className="font-heading text-[18px] font-bold">{missedDetails.full_name}</div>
              <div className="text-[13px] text-[#4B5E65]">
                {missedDetails.approx_age != null ? `Age ${missedDetails.approx_age} · ` : ""}
                Language: {missedDetails.preferred_lang || "Telugu"}
              </div>
              {missedDetails.clothing_desc && (
                <div className="text-[13px] text-[#4B5E65]">
                  <strong>Clothing:</strong> {missedDetails.clothing_desc}
                </div>
              )}
              {missedDetails.identifying_desc && (
                <div className="text-[13px] text-[#4B5E65]">
                  <strong>Identifying marks:</strong> {missedDetails.identifying_desc}
                </div>
              )}
              {missedDetails.last_seen_zone && (
                <div className="text-[13px] text-[#4B5E65]">
                  <strong>Last seen location:</strong> {missedDetails.last_seen_zone}
                </div>
              )}
              {missedDetails.notes && (
                <div className="text-[13px] text-[#4B5E65]">
                  <strong>Guardian note:</strong> {missedDetails.notes}
                </div>
              )}
            </div>
          )}
        </SurfaceCard>
      </div>
    );
  }

  // Screen 11 · Public QR scan result
  if (data.viewer_scope === "PUBLIC") {
    return (
      <div className="space-y-5">
        <div className="space-y-2">
          <Eyebrow>WRISTBAND RECOGNISED</Eyebrow>
          <MobileTitle>
            Thank you for
            <br />
            helping.
          </MobileTitle>
          <MobileSubtitle>This wristband is registered.</MobileSubtitle>
        </div>

        <SurfaceCard className="space-y-2">
          <div className="flex items-center justify-between gap-2">
            <div>
              <div className="text-[11px] font-bold uppercase tracking-[0.05em] text-[#52646B]">
                PILGRIM SUMMARY
              </div>
              <div className="font-heading text-[20px] font-bold text-[#132F3B]">
                {effectivePilgrimName}
              </div>
            </div>
            <span
              className={`shrink-0 rounded-full px-3.5 py-1.5 text-[12px] font-bold uppercase tracking-[0.04em] ${
                isMissed ? "bg-[#FCEBE7] text-[#A33327]" : "bg-[#D9EEE5] text-[#087F70]"
              }`}
            >
              {isMissed ? "MISSED" : "SAFE"}
            </span>
          </div>
          <div className="text-[13px] font-medium text-[#4B5E65]">
            Reg ID: <strong className="text-[#132F3B]">{effectiveRegId}</strong>
          </div>
        </SurfaceCard>

        {renderMissedPilgrimTools()}
        {renderSafeGenerateMissingSection()}

        {!isMissed && (
          <>
            <MintNotice>
              For their privacy, personal details are only available to authorised staff.
            </MintNotice>

            <SurfaceCard className="space-y-3.5">
              <h2 className="font-heading text-[20px] font-bold text-[#132F3B]">
                Tell a helpdesk where you are
              </h2>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  tipMutation.mutate({
                    observed_zone: landmark,
                    description: `Wristband ${data.printable_ref || token} scanned by public finder near ${landmark}`,
                  });
                }}
                className="space-y-3"
              >
                <div className="space-y-1.5">
                  <label htmlFor="public-landmark" className="block text-[14px] font-medium text-[#132F3B]">
                    Current landmark
                  </label>
                  <input
                    id="public-landmark"
                    type="text"
                    required
                    value={landmark}
                    onChange={(e) => setLandmark(e.target.value)}
                    placeholder="Near Gate 3"
                    className={mobileInputClass}
                  />
                </div>
                <button
                  type="submit"
                  disabled={tipMutation.isPending}
                  className={primaryTealBtnClass}
                >
                  {tipMutation.isPending ? "Sharing..." : "Share sighting with staff"}
                </button>
              </form>
            </SurfaceCard>
          </>
        )}

        {claimError && (
          <div role="alert" className="bg-[#FCEBE7] text-[#A33327] text-sm rounded-[12px] p-3.5">
            {claimError}
          </div>
        )}

        <button
          type="button"
          onClick={() => setShowDirections(true)}
          className={secondaryWhiteBtnClass}
        >
          Directions to nearest helpdesk
        </button>

        <p className="text-[12px] text-[#52646B]">
          A QR scan does not authorise a handover. Staff will verify the family relationship.
        </p>
      </div>
    );
  }

  // Own family / Staff scan view
  if (data.viewer_scope === "OWN_FAMILY" || data.viewer_scope === "STAFF") {
    return (
      <div className="space-y-5">
        <div className="space-y-2">
          <div className="flex items-center justify-between gap-2">
            <Eyebrow>
              {data.viewer_scope === "STAFF" ? "AUTHORISED STAFF VIEW" : "REGISTERED MEMBER"}
            </Eyebrow>
            <span
              className={`shrink-0 rounded-full px-3.5 py-1 text-[12px] font-bold uppercase tracking-[0.04em] ${
                isMissed ? "bg-[#FCEBE7] text-[#A33327]" : "bg-[#D9EEE5] text-[#087F70]"
              }`}
            >
              {isMissed ? "MISSED" : "SAFE"}
            </span>
          </div>
          <MobileTitle>{data.member?.full_name || "Registered wristband"}</MobileTitle>
          <MobileSubtitle>
            Reference: {data.printable_ref} · Reg ID: {effectiveRegId}
          </MobileSubtitle>
        </div>

        {renderMissedPilgrimTools()}
        {data.viewer_scope === "STAFF" && renderSafeGenerateMissingSection()}

        {data.member && (
          <SurfaceCard className="space-y-1.5">
            <h2 className="font-heading text-[18px] font-bold text-[#132F3B]">
              Family {data.family_ref}
            </h2>
            <p className="text-[14px] text-[#4B5E65]">
              Relationship: {data.member.relationship_to_guardian}
              {data.member.approx_age != null ? ` · ${data.member.approx_age} years` : ""}
            </p>
            {data.member.event_clothing && (
              <p className="text-[14px] text-[#4B5E65]">Description: {data.member.event_clothing}</p>
            )}
          </SurfaceCard>
        )}

        {!isMissed && data.emergency_contacts.length > 0 && (
          <MintNotice className="space-y-1">
            <div className="text-[11px] font-bold uppercase tracking-[0.05em] text-[#087F70]">
              Emergency contacts
            </div>
            {data.emergency_contacts.map((c) => (
              <div key={c.id} className="text-[14px]">
                {c.name} ({c.relationship_label}): <strong>{c.phone_e164}</strong>
              </div>
            ))}
          </MintNotice>
        )}

        {data.viewer_scope === "STAFF" ? (
          <Link to="/staff/cases" className={primaryTealBtnClass}>
            Open staff cases desk
          </Link>
        ) : !isMissed ? (
          <Link to="/family" className={primaryTealBtnClass}>
            Open my family dashboard
          </Link>
        ) : null}
      </div>
    );
  }

  // Screen 16 · Optional photo consent for unassigned tag flow
  if (showPhotoConsent) {
    return (
      <PhotoConsentCaptureView
        onCaptured={(dataUrl, fileLabel) => {
          setPhotoBase64(dataUrl);
          setPhotoLabel(fileLabel);
          setPhotoConsent(true);
          setShowPhotoConsent(false);
        }}
        onSkip={() => {
          setPhotoConsent(false);
          setPhotoBase64(null);
          setPhotoLabel(null);
          setShowPhotoConsent(false);
        }}
      />
    );
  }

  // UNASSIGNED tag activation flow matching Screens 02 -> 03 -> 05
  const handleOtpStep = async (e: React.FormEvent) => {
    e.preventDefault();
    setClaimError(null);
    try {
      if (!otpSent) {
        await requestGuardianOtp({ phone, preferred_lang: "en" });
        setOtpSent(true);
      } else {
        const resp = await verifyGuardianOtp({
          phone,
          code: otpCode,
          preferred_lang: "en",
        });
        applyAuthResponse(resp);
      }
    } catch (err) {
      setClaimError(err instanceof ApiClientError ? err.message : "OTP step failed");
    }
  };

  const handleClaim = (e: React.FormEvent) => {
    e.preventDefault();
    setClaimError(null);
    const langCode = preferredLang.toLowerCase().startsWith("te")
      ? "te"
      : preferredLang.toLowerCase().startsWith("hi")
        ? "hi"
        : "en";
    claimMutation.mutate({
      token,
      preferred_lang: langCode,
      consent_accepted: true,
      member: {
        full_name: fullName,
        approx_age: approxAge ? Number(approxAge) : undefined,
        preferred_lang: langCode,
        relationship_to_guardian: relationship,
        event_clothing: clothing || undefined,
        photo_base64: photoBase64 || undefined,
      },
    });
  };

  return (
    <div className="space-y-5">
      <div className="space-y-2">
        <Eyebrow>FAMILY REGISTRATION · {data.printable_ref}</Eyebrow>
        <MobileTitle>
          {!user
            ? otpSent
              ? "Check your messages"
              : "Start with your phone number."
            : "Who’s joining you?"}
        </MobileTitle>
        <MobileSubtitle>
          {!user
            ? otpSent
              ? `Enter the 6-digit code sent to ${phone}.`
              : "Verify your mobile number to assign this wristband to your family."
            : "Only authorised staff can view sensitive details."}
        </MobileSubtitle>
      </div>

      {claimError && (
        <div role="alert" className="bg-[#FCEBE7] text-[#A33327] text-sm rounded-[12px] p-3.5">
          {claimError}
        </div>
      )}

      {!user ? (
        <form onSubmit={handleOtpStep} className="space-y-4">
          {!otpSent ? (
            <>
              <div className="space-y-1.5">
                <label className="block text-[14px] font-medium text-[#132F3B]">Mobile number</label>
                <input
                  type="tel"
                  required
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                  placeholder="+91 9XXXX XX482"
                  className={mobileInputClass}
                />
              </div>
              <MintNotice>
                We’ll send a one-time code to verify your number. Your contact stays private.
              </MintNotice>
              <button type="submit" className={primaryTealBtnClass}>
                Send verification code
              </button>
            </>
          ) : (
            <>
              <div className="space-y-1.5">
                <label className="block text-[14px] font-medium text-[#132F3B]">
                  Verification code
                </label>
                <input
                  type="text"
                  inputMode="numeric"
                  required
                  value={otpCode}
                  onChange={(e) => setOtpCode(e.target.value)}
                  placeholder="•  •  •  •  •  •"
                  className={`${mobileInputClass} tracking-[0.28em] font-semibold`}
                />
              </div>
              <button type="submit" className={primaryTealBtnClass}>
                Verify &amp; continue
              </button>
              <button
                type="button"
                onClick={() => setOtpSent(false)}
                className={secondaryWhiteBtnClass}
              >
                Change mobile number
              </button>
            </>
          )}
        </form>
      ) : (
        <form onSubmit={handleClaim} className="space-y-4">
          <div className="space-y-1.5">
            <label className="block text-[14px] font-medium text-[#132F3B]">Full name</label>
            <input
              type="text"
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Lakshmi Rao"
              className={mobileInputClass}
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <label className="block text-[14px] font-medium text-[#132F3B]">Age</label>
              <input
                type="number"
                min={0}
                max={120}
                value={approxAge}
                onChange={(e) => setApproxAge(e.target.value)}
                placeholder="68"
                className={mobileInputClass}
              />
            </div>
            <div className="space-y-1.5">
              <label className="block text-[14px] font-medium text-[#132F3B]">Language</label>
              <input
                type="text"
                value={preferredLang}
                onChange={(e) => setPreferredLang(e.target.value)}
                placeholder="Telugu"
                className={mobileInputClass}
              />
            </div>
          </div>

          <div className="space-y-1.5">
            <label className="block text-[14px] font-medium text-[#132F3B]">
              Helpful description
            </label>
            <input
              type="text"
              value={clothing}
              onChange={(e) => setClothing(e.target.value)}
              placeholder="Blue sari, glasses"
              className={mobileInputClass}
            />
          </div>

          <div className="space-y-1.5">
            <label className="block text-[14px] font-medium text-[#132F3B]">Relationship</label>
            <input
              type="text"
              required
              value={relationship}
              onChange={(e) => setRelationship(e.target.value)}
              placeholder="Child / Elderly pilgrim"
              className={mobileInputClass}
            />
          </div>

          <div className="bg-[#D9EEE5] rounded-[16px] p-5 space-y-3">
            <h2 className="font-heading text-[18px] font-bold text-[#132F3B]">
              Optional photo identification
            </h2>
            <p className="text-[13px] leading-[1.48] text-[#4B5E65]">
              I consent to using a photo to help authorised staff identify this family member if separated.
            </p>
            {photoConsent && (
              <div className="flex items-center gap-3">
                {photoBase64 && (
                  <img
                    src={photoBase64}
                    alt="Consented preview"
                    className="w-12 h-12 rounded-[8px] object-cover border border-white shadow-sm"
                  />
                )}
                <p className="text-[12px] font-semibold text-[#087F70]">
                  Photo consent recorded{photoLabel ? ` · ${photoLabel}` : ""}
                </p>
              </div>
            )}
            <button
              type="button"
              onClick={() => setShowPhotoConsent(true)}
              className={secondaryWhiteBtnClass}
            >
              Add consented photo
            </button>
          </div>

          <button
            type="submit"
            disabled={claimMutation.isPending}
            className={primaryTealBtnClass}
          >
            {claimMutation.isPending ? "Saving..." : "Save member & assign wristband"}
          </button>

          <p className="text-[12px] text-[#52646B]">
            For a child, consent must come from their guardian.
          </p>
        </form>
      )}
    </div>
  );
}
