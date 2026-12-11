import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Camera, ImageIcon, MapPin, Sparkles, X } from "lucide-react";
import { Link } from "react-router-dom";
import { ApiClientError, fetchPublicHelpdesks } from "../api/client";
import { PublicAiCandidate, publicAiSearchMissing, publicFaceScanMissing } from "../api/matching";
import { TagScanLocationResponse } from "../api/qrFamily";
import { PublicFoundTipItem, reportMatchedMissingLocation, submitPublicFoundTip } from "../api/reports";
import { LiveOpenStreetMap } from "../components/LiveOpenStreetMap";
import { compressImageFileToBase64 } from "../utils/imageResize";
import { getAutoLocationWithFallback } from "../utils/openStreetMap";
import {
  Eyebrow,
  MintNotice,
  MintPill,
  MobileSubtitle,
  MobileTitle,
  SurfaceCard,
  UrgentPill,
  mobileInputClass,
  primaryTealBtnClass,
  secondaryWhiteBtnClass,
} from "../components/MobileUI";
import { SafeDirectionsView } from "../components/SafeDirectionsView";

type FinderStep = "HUB" | "SEARCH" | "FACE_SCAN" | "RESULTS" | "REPORT_DETAIL" | "NO_MATCH" | "SUBMITTED" | "DIRECTIONS";

function parseApproxAge(raw: string): number | undefined {
  const nums = raw.match(/\d+/g);
  if (!nums || nums.length === 0) return undefined;
  if (nums.length === 1) return Number(nums[0]);
  const a = Number(nums[0]);
  const b = Number(nums[1]);
  return Math.round((a + b) / 2);
}

export function FoundSomeonePage() {
  const queryClient = useQueryClient();
  const [step, setStep] = useState<FinderStep>("HUB");
  const [prevStepBeforeDir, setPrevStepBeforeDir] = useState<FinderStep>("HUB");

  // Search & Face Scan state
  const faceCameraRef = useRef<HTMLInputElement | null>(null);
  const faceGalleryRef = useRef<HTMLInputElement | null>(null);
  const [approxAgeInput, setApproxAgeInput] = useState("");
  const [clothingSearch, setClothingSearch] = useState("");
  const [zoneSearch, setZoneSearch] = useState("");
  const [facePreviewUrl, setFacePreviewUrl] = useState<string | null>(null);
  const [faceMimeType, setFaceMimeType] = useState("image/jpeg");
  const [searchResults, setSearchResults] = useState<PublicAiCandidate[]>([]);
  const [resultModelUsed, setResultModelUsed] = useState<string>("");
  const [resultSummary, setResultSummary] = useState<string>("");
  const [lastQueryType, setLastQueryType] = useState<"SEARCH" | "FACE_SCAN">("SEARCH");
  const [selectedMatch, setSelectedMatch] = useState<PublicAiCandidate | null>(null);
  const [matchLocStatus, setMatchLocStatus] = useState<"IDLE" | "LOCATING" | "SAVED" | "ERROR">("IDLE");
  const [matchLocResult, setMatchLocResult] = useState<TagScanLocationResponse | null>(null);
  const [matchLocNote, setMatchLocNote] = useState("");

  // Optional direct tip state
  const [showGeneralTipForm, setShowGeneralTipForm] = useState(false);
  const [observedZone, setObservedZone] = useState("");
  const [description, setDescription] = useState("");
  const [contact, setContact] = useState("");
  const [submittedTip, setSubmittedTip] = useState<PublicFoundTipItem | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const helpdesksQuery = useQuery({
    queryKey: ["public-helpdesks"],
    queryFn: () => fetchPublicHelpdesks(),
  });
  const primaryDesk = helpdesksQuery.data?.[0];

  const searchMutation = useMutation({
    mutationFn: publicAiSearchMissing,
    onSuccess: (res) => {
      setErrorMsg(null);
      setLastQueryType("SEARCH");
      setResultModelUsed(res.model_used);
      setResultSummary(res.extracted_summary);
      setSearchResults(res.candidates);
      if (res.candidates.length > 0) {
        setStep("RESULTS");
      } else {
        setStep("NO_MATCH");
      }
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Search failed");
    },
  });

  const faceScanMutation = useMutation({
    mutationFn: publicFaceScanMissing,
    onSuccess: (res) => {
      setErrorMsg(null);
      setLastQueryType("FACE_SCAN");
      setResultModelUsed(res.model_used);
      setResultSummary(res.extracted_summary);
      setSearchResults(res.candidates);
      if (res.candidates.length > 0) {
        setStep("RESULTS");
      } else {
        setStep("NO_MATCH");
      }
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Face scan failed");
    },
  });

  const handleFaceFileSelected = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setErrorMsg(null);
    try {
      const { dataUrl, mimeType } = await compressImageFileToBase64(file, 640);
      setFacePreviewUrl(dataUrl);
      setFaceMimeType(mimeType);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not read photo");
    } finally {
      e.target.value = "";
    }
  };

  const tipMutation = useMutation({
    mutationFn: (payload: {
      observed_zone: string;
      description: string;
      finder_contact_optional?: string;
      safe_location_note?: string;
      public_disclosure_id?: string;
      missing_report_id?: string;
    }) => submitPublicFoundTip(payload),
    onSuccess: (data) => {
      setSubmittedTip(data);
      setErrorMsg(null);
      setShowGeneralTipForm(false);
      setStep("SUBMITTED");
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Could not submit sighting");
    },
  });

  const openDirectionsFrom = (from: FinderStep) => {
    setPrevStepBeforeDir(from);
    setStep("DIRECTIONS");
  };

  async function autoUpdateMatchedReportLocation(
    candidate: PublicAiCandidate,
    customNote?: string
  ) {
    if (!candidate.missing_report_id) return;
    setMatchLocStatus("LOCATING");
    setErrorMsg(null);
    try {
      const detected = await getAutoLocationWithFallback(
        zoneSearch.trim() || primaryDesk?.zone || candidate.last_seen_zone
      );
      const saved = await reportMatchedMissingLocation(candidate.missing_report_id, {
        lat: detected.lat,
        lng: detected.lng,
        location_label: detected.label,
        scanner_note: customNote?.trim() || undefined,
      });
      setMatchLocResult(saved);
      setMatchLocStatus("SAVED");
      void queryClient.invalidateQueries({ queryKey: ["staff-missing-reports"] });
      void queryClient.invalidateQueries({ queryKey: ["family-missing-reports"] });
    } catch (err) {
      setMatchLocStatus("ERROR");
      setErrorMsg(
        err instanceof ApiClientError
          ? err.message
          : "Could not update report location automatically."
      );
    }
  }

  function openMatchedReport(candidate: PublicAiCandidate) {
    setSelectedMatch(candidate);
    setMatchLocResult(null);
    setMatchLocNote("");
    setMatchLocStatus("IDLE");
    setStep("REPORT_DETAIL");
    if (candidate.missing_report_id) {
      void autoUpdateMatchedReportLocation(candidate);
    }
  }

  // Screen 09 · Safe meeting directions
  if (step === "DIRECTIONS") {
    return (
      <SafeDirectionsView
        deskName={primaryDesk?.name || "Desk 04"}
        deskZone={primaryDesk?.zone || "Kotilingala Ghat"}
        locationDesc={primaryDesk?.location_desc || "Gate 3"}
        backLabel="Back"
        onBack={() => setStep(prevStepBeforeDir)}
      />
    );
  }

  // Screen 14 · Sighting submitted
  if (step === "SUBMITTED") {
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
            Your sighting has been recorded ({submittedTip?.tip_ref || "SS-TIP"}).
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

        <div className="space-y-3 pt-1">
          <button
            type="button"
            onClick={() => openDirectionsFrom("SUBMITTED")}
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

  // Matched Report Detail & Live Location Update -> Notifies Consent Parent
  if (step === "REPORT_DETAIL" && selectedMatch) {
    const deskName = primaryDesk?.name || "Desk 04";
    const deskShort = deskName.split("·")[0].trim();

    return (
      <div className="space-y-5">
        <div className="space-y-2">
          <Eyebrow>MATCHED MISSING REPORT · {selectedMatch.report_ref}</Eyebrow>
          <MobileTitle>{selectedMatch.public_alias}</MobileTitle>
          <MobileSubtitle>
            {selectedMatch.score}% match · Last seen near {selectedMatch.last_seen_zone}
          </MobileSubtitle>
        </div>

        {errorMsg && (
          <div role="alert" className="bg-[#FCEBE7] text-[#A33327] text-sm rounded-[12px] p-3.5">
            {errorMsg}
          </div>
        )}

        <SurfaceCard className="space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <UrgentPill>
              {selectedMatch.has_active_missing_report ? `REPORT · ${selectedMatch.report_ref}` : "REGISTERED MATCH"}
            </UrgentPill>
            <span className="px-2.5 py-0.5 rounded-full bg-[#D9EEE5] text-[#087F70] text-[11px] font-bold">
              {selectedMatch.score}% probable match
            </span>
          </div>
          {selectedMatch.approx_age_range && (
            <p className="text-[14px] text-[#4B5E65]">
              Approximate age: <strong>{selectedMatch.approx_age_range}</strong>
            </p>
          )}
          {selectedMatch.clothing_summary && (
            <p className="text-[14px] text-[#4B5E65]">
              Clothing / dress: <strong>{selectedMatch.clothing_summary}</strong>
            </p>
          )}
          <p className="text-[13px] text-[#087F70] font-medium">{selectedMatch.reason}</p>
        </SurfaceCard>

        {selectedMatch.missing_report_id ? (
          <SurfaceCard className="space-y-3.5 border-[#087F70]/30 bg-[#F4FAF7]">
            <div className="flex items-center gap-2 text-[#087F70] font-bold text-[12px] uppercase tracking-[0.05em]">
              <MapPin className="w-4 h-4" />
              LIVE LOCATION UPDATE TO CONSENT PARENT
            </div>

            {matchLocStatus === "LOCATING" && (
              <p className="text-[13px] text-[#4B5E65]">
                Capturing your GPS &amp; OpenStreetMap location and notifying the consent parent...
              </p>
            )}

            {matchLocResult && (
              <div className="bg-white border border-[#DCE5E2] rounded-[12px] p-3 text-[13px] text-[#132F3B] space-y-1">
                <div className="font-semibold text-[#087F70]">
                  Report {matchLocResult.report_ref} updated &amp; consent parent notified
                </div>
                <div>Updated location: {matchLocResult.last_found_zone}</div>
                {typeof matchLocResult.last_found_lat === "number" &&
                  typeof matchLocResult.last_found_lng === "number" && (
                    <div className="text-[12px] text-[#52646B] tabular-nums">
                      OpenStreetMap: {matchLocResult.last_found_lat.toFixed(5)},{" "}
                      {matchLocResult.last_found_lng.toFixed(5)}
                    </div>
                  )}
              </div>
            )}

            {matchLocResult &&
              typeof matchLocResult.last_found_lat === "number" &&
              typeof matchLocResult.last_found_lng === "number" && (
                <LiveOpenStreetMap
                  pilgrimLat={matchLocResult.last_found_lat}
                  pilgrimLng={matchLocResult.last_found_lng}
                  pilgrimLabel={selectedMatch.public_alias}
                  pilgrimZone={matchLocResult.last_found_zone}
                  heightClass="h-52"
                />
              )}

            <input
              type="text"
              value={matchLocNote}
              onChange={(e) => setMatchLocNote(e.target.value)}
              placeholder="Optional note (e.g. Waiting near Gate 2 police post)"
              className={mobileInputClass}
            />

            <button
              type="button"
              disabled={matchLocStatus === "LOCATING"}
              onClick={() => void autoUpdateMatchedReportLocation(selectedMatch, matchLocNote)}
              className={primaryTealBtnClass}
            >
              {matchLocStatus === "LOCATING"
                ? "Updating location & notifying parent..."
                : matchLocStatus === "SAVED"
                  ? "Refresh GPS location & re-notify parent"
                  : "Capture live GPS & update report location"}
            </button>
          </SurfaceCard>
        ) : (
          <SurfaceCard className="space-y-3">
            <p className="text-[14px] text-[#4B5E65]">
              This registered pilgrim does not have an active missing report yet. Share a sighting note or take them to {deskName}.
            </p>
            <button
              type="button"
              disabled={tipMutation.isPending}
              onClick={() =>
                tipMutation.mutate({
                  observed_zone: zoneSearch.trim() || selectedMatch.last_seen_zone,
                  description: `Registered pilgrim match (${selectedMatch.report_ref}) found near ${zoneSearch.trim() || selectedMatch.last_seen_zone}`,
                })
              }
              className={primaryTealBtnClass}
            >
              {tipMutation.isPending ? "Sharing..." : "Notify helpdesk staff"}
            </button>
          </SurfaceCard>
        )}

        <div className="space-y-2.5">
          <button
            type="button"
            onClick={() => openDirectionsFrom("REPORT_DETAIL")}
            className={secondaryWhiteBtnClass}
          >
            Directions to {deskShort}
          </button>
          <button
            type="button"
            onClick={() => setStep("RESULTS")}
            className={secondaryWhiteBtnClass}
          >
            Back to matched results
          </button>
        </div>
      </div>
    );
  }

  // Screen 13 · Approved public results
  if (step === "RESULTS") {
    const mostProbable = searchResults[0];
    return (
      <div className="space-y-5">
        <div className="space-y-2">
          <Eyebrow>SEARCH RESULTS</Eyebrow>
          <MobileTitle>
            Could this be
            <br />
            the person?
          </MobileTitle>
          <MobileSubtitle>
            {searchResults.length} active{" "}
            {searchResults.length === 1 ? "report matches" : "reports match"}{" "}
            {lastQueryType === "FACE_SCAN" ? "the scanned face" : "your description"}.
          </MobileSubtitle>
          {resultSummary && (
            <p className="text-[12px] text-[#52646B]">
              AI Summary ({resultModelUsed || "Gemini"}): {resultSummary}
            </p>
          )}
        </div>

        {errorMsg && (
          <div role="alert" className="bg-[#FCEBE7] text-[#A33327] text-sm rounded-[12px] p-3.5">
            {errorMsg}
          </div>
        )}

        {mostProbable && mostProbable.missing_report_id && (
          <button
            type="button"
            onClick={() => openMatchedReport(mostProbable)}
            className={primaryTealBtnClass}
          >
            Open most probable report ({mostProbable.report_ref}) &amp; update location →
          </button>
        )}

        <div className="space-y-4">
          {searchResults.map((c, idx) => (
            <SurfaceCard
              key={c.missing_report_id || c.member_id || c.report_ref}
              className={`space-y-3 ${idx === 0 ? "border-2 border-[#087F70]" : ""}`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  {idx === 0 && (
                    <span className="px-2.5 py-0.5 rounded-full bg-[#087F70] text-white text-[10px] font-bold uppercase tracking-wider">
                      MOST PROBABLE MATCH
                    </span>
                  )}
                  <UrgentPill>
                    {c.has_active_missing_report ? `ACTIVE MISSING · ${c.report_ref}` : "REGISTERED MATCH"}
                  </UrgentPill>
                </div>
                <span className="px-2.5 py-0.5 rounded-full bg-[#D9EEE5] text-[#087F70] text-[11px] font-bold">
                  {c.score}% match
                  {typeof c.embedding_similarity === "number" ? ` · ${c.embedding_similarity}% embedding` : ""}
                </span>
              </div>
              <h2 className="font-heading text-[20px] font-bold text-[#132F3B]">
                {c.public_alias}
                {c.approx_age_range ? ` · ~${c.approx_age_range}` : ""}
              </h2>
              <div className="text-[14px] leading-[1.52] text-[#4B5E65] space-y-1">
                {c.clothing_summary && <p>Clothing: {c.clothing_summary}</p>}
                <p>Last seen: {c.last_seen_zone}</p>
                <p className="text-[13px] text-[#087F70] font-medium">{c.reason}</p>
              </div>
              {c.missing_report_id ? (
                <button
                  type="button"
                  onClick={() => openMatchedReport(c)}
                  className={primaryTealBtnClass}
                >
                  Open report &amp; update location →
                </button>
              ) : (
                <button
                  type="button"
                  disabled={tipMutation.isPending}
                  onClick={() =>
                    tipMutation.mutate({
                      observed_zone: zoneSearch.trim() || c.last_seen_zone,
                      description:
                        [
                          lastQueryType === "FACE_SCAN" ? "Matched via face embedding scan" : "",
                          clothingSearch.trim(),
                          approxAgeInput.trim() ? `Age ~${approxAgeInput}` : "",
                        ]
                          .filter(Boolean)
                          .join(", ") || `Possible match to ${c.public_alias}`,
                      public_disclosure_id: c.public_disclosure_id || undefined,
                      missing_report_id: c.missing_report_id || undefined,
                    })
                  }
                  className={primaryTealBtnClass}
                >
                  {tipMutation.isPending ? "Sharing with staff..." : "I may have found this person"}
                </button>
              )}
            </SurfaceCard>
          ))}
        </div>

        <MintNotice>
          This is a possible match. Please take the person to a staffed helpdesk for verification.
        </MintNotice>

        <button
          type="button"
          onClick={() => setStep("NO_MATCH")}
          className={secondaryWhiteBtnClass}
        >
          None of these match
        </button>
      </div>
    );
  }

  // Screen 15 · No public match
  if (step === "NO_MATCH") {
    return (
      <div className="space-y-5">
        <div className="space-y-2">
          <Eyebrow>SEARCH RESULTS</Eyebrow>
          <MobileTitle>No report found yet.</MobileTitle>
          <MobileSubtitle>
            They may not have been reported missing. Help is still available.
          </MobileSubtitle>
        </div>

        <SurfaceCard className="space-y-2">
          <h2 className="font-heading text-[20px] font-bold text-[#132F3B]">
            Bring them to a helpdesk
          </h2>
          <p className="text-[14px] leading-[1.55] text-[#4B5E65]">
            Staff can create a found-person record, even without a name or wristband. It can be linked to a missing report later.
          </p>
        </SurfaceCard>

        <div className="space-y-3">
          <button
            type="button"
            onClick={() => openDirectionsFrom("NO_MATCH")}
            className={primaryTealBtnClass}
          >
            Directions to a helpdesk
          </button>
          <button
            type="button"
            onClick={() => setStep(lastQueryType === "FACE_SCAN" ? "FACE_SCAN" : "SEARCH")}
            className={secondaryWhiteBtnClass}
          >
            {lastQueryType === "FACE_SCAN" ? "Try another face photo" : "Change search details"}
          </button>
          <button
            type="button"
            onClick={() => setStep(lastQueryType === "FACE_SCAN" ? "SEARCH" : "FACE_SCAN")}
            className={secondaryWhiteBtnClass}
          >
            {lastQueryType === "FACE_SCAN" ? "Search by description instead" : "Scan face instead"}
          </button>
        </div>

        <p className="text-[12px] text-[#52646B]">
          Never assume no search result means the person is not registered.
        </p>

        <div className="pt-1">
          <button
            type="button"
            onClick={() => {
              setObservedZone(zoneSearch);
              setDescription(clothingSearch);
              setShowGeneralTipForm((v) => !v);
            }}
            className="text-[13px] font-semibold text-[#087F70] hover:underline"
          >
            {showGeneralTipForm ? "Hide sighting form" : "Or share a sighting note with staff"}
          </button>
        </div>

        {showGeneralTipForm && (
          <SurfaceCard>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                tipMutation.mutate({
                  observed_zone: observedZone,
                  description,
                  finder_contact_optional: contact || undefined,
                });
              }}
              className="space-y-3"
            >
              <div className="space-y-1.5">
                <label className="block text-[13px] font-medium text-[#132F3B]">
                  Current landmark
                </label>
                <input
                  type="text"
                  required
                  value={observedZone}
                  onChange={(e) => setObservedZone(e.target.value)}
                  placeholder="Near Gate 3"
                  className={mobileInputClass}
                />
              </div>
              <div className="space-y-1.5">
                <label className="block text-[13px] font-medium text-[#132F3B]">
                  Description
                </label>
                <textarea
                  rows={2}
                  required
                  minLength={5}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Approximate age, clothing, language spoken"
                  className="w-full p-3 bg-white border border-[#D3DBD7] rounded-[12px] text-[14px]"
                />
              </div>
              <div className="space-y-1.5">
                <label className="block text-[13px] font-medium text-[#132F3B]">
                  Your contact (optional, staff only)
                </label>
                <input
                  type="text"
                  value={contact}
                  onChange={(e) => setContact(e.target.value)}
                  placeholder="+91 98..."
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
        )}
      </div>
    );
  }

  // Face Scan against stored PostgreSQL embeddings + Gemini Vision
  if (step === "FACE_SCAN") {
    return (
      <div className="space-y-5">
        <div className="space-y-2">
          <Eyebrow>SCAN FACE · IMAGE EMBEDDING MATCH</Eyebrow>
          <MobileTitle>
            Scan pilgrim face
            <br />
            to check records.
          </MobileTitle>
          <MobileSubtitle>
            Matches the face embedding against registered photos stored safely in the database.
          </MobileSubtitle>
        </div>

        {errorMsg && (
          <div role="alert" className="bg-[#FCEBE7] text-[#A33327] text-sm rounded-[12px] p-3.5">
            {errorMsg}
          </div>
        )}

        <input
          ref={faceCameraRef}
          type="file"
          accept="image/*"
          capture="environment"
          className="hidden"
          onChange={handleFaceFileSelected}
        />
        <input
          ref={faceGalleryRef}
          type="file"
          accept="image/*"
          className="hidden"
          onChange={handleFaceFileSelected}
        />

        <SurfaceCard className="space-y-4">
          {facePreviewUrl ? (
            <div className="relative rounded-[12px] overflow-hidden border border-[#DDE3DF] bg-black/5">
              <img
                src={facePreviewUrl}
                alt="Pilgrim face preview"
                className="w-full max-h-60 object-contain"
              />
              <button
                type="button"
                onClick={() => setFacePreviewUrl(null)}
                className="absolute top-2 right-2 w-8 h-8 rounded-full bg-white/90 text-[#A33327] flex items-center justify-center shadow"
                aria-label="Remove face photo"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          ) : (
            <div className="h-40 rounded-[12px] bg-[#F7F8F4] border border-dashed border-[#C7D3CE] flex items-center justify-center text-[13px] text-[#52646B] px-4 text-center">
              Snap a clear photo of the pilgrim or upload one from your gallery.
            </div>
          )}

          <div className="grid grid-cols-2 gap-2.5">
            <button
              type="button"
              onClick={() => faceCameraRef.current?.click()}
              className="h-12 rounded-[12px] border border-[#D3DBD7] bg-white hover:bg-[#F7F8F4] text-[#132F3B] text-[14px] font-semibold inline-flex items-center justify-center gap-2"
            >
              <Camera className="w-4 h-4 text-[#087F70]" />
              Snap Photo
            </button>
            <button
              type="button"
              onClick={() => faceGalleryRef.current?.click()}
              className="h-12 rounded-[12px] border border-[#D3DBD7] bg-white hover:bg-[#F7F8F4] text-[#132F3B] text-[14px] font-semibold inline-flex items-center justify-center gap-2"
            >
              <ImageIcon className="w-4 h-4 text-[#087F70]" />
              Upload Gallery
            </button>
          </div>

          <div className="space-y-1.5">
            <label htmlFor="face-zone" className="block text-[13px] font-medium text-[#132F3B]">
              Found near (optional)
            </label>
            <input
              id="face-zone"
              type="text"
              value={zoneSearch}
              onChange={(e) => setZoneSearch(e.target.value)}
              placeholder="Ghat 12 / Gate 3"
              className={mobileInputClass}
            />
          </div>

          <button
            type="button"
            disabled={!facePreviewUrl || faceScanMutation.isPending}
            onClick={() => {
              if (!facePreviewUrl) return;
              faceScanMutation.mutate({
                image_base64: facePreviewUrl,
                image_mime_type: faceMimeType,
                found_zone: zoneSearch.trim() || undefined,
                approx_age: parseApproxAge(approxAgeInput),
                top_k: 5,
              });
            }}
            className={primaryTealBtnClass}
          >
            {faceScanMutation.isPending ? "Scanning embeddings..." : "Scan face & check database"}
          </button>
        </SurfaceCard>

        <button
          type="button"
          onClick={() => setStep("SEARCH")}
          className={secondaryWhiteBtnClass}
        >
          Search by description instead
        </button>
        <button
          type="button"
          onClick={() => setStep("HUB")}
          className={secondaryWhiteBtnClass}
        >
          Back
        </button>
      </div>
    );
  }

  // Screen 12 · QR-independent public description search (powered by Gemini AI)
  if (step === "SEARCH") {
    return (
      <div className="space-y-5">
        <div className="space-y-2">
          <Eyebrow>ACTIVE MISSING REPORTS · GEMINI AI</Eyebrow>
          <MobileTitle>
            No wristband?
            <br />
            Start here.
          </MobileTitle>
          <MobileSubtitle>
            Enter age, dress, and location to check active missing cases with Gemini AI.
          </MobileSubtitle>
        </div>

        {errorMsg && (
          <div role="alert" className="bg-[#FCEBE7] text-[#A33327] text-sm rounded-[12px] p-3.5">
            {errorMsg}
          </div>
        )}

        <form
          onSubmit={(e) => {
            e.preventDefault();
            searchMutation.mutate({
              approx_age: parseApproxAge(approxAgeInput),
              found_zone: zoneSearch || undefined,
              clothing_desc: clothingSearch || undefined,
            });
          }}
          className="space-y-4"
        >
          <div className="space-y-1.5">
            <label htmlFor="search-age" className="block text-[14px] font-medium text-[#132F3B]">
              Approximate age
            </label>
            <input
              id="search-age"
              type="text"
              value={approxAgeInput}
              onChange={(e) => setApproxAgeInput(e.target.value)}
              placeholder="6–10 years"
              className={mobileInputClass}
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="search-clothing" className="block text-[14px] font-medium text-[#132F3B]">
              Dress / clothing or identifying details
            </label>
            <input
              id="search-clothing"
              type="text"
              value={clothingSearch}
              onChange={(e) => setClothingSearch(e.target.value)}
              placeholder="Yellow t-shirt and blue shorts"
              className={mobileInputClass}
            />
          </div>

          <div className="space-y-1.5">
            <label htmlFor="search-zone" className="block text-[14px] font-medium text-[#132F3B]">
              Last seen / found near
            </label>
            <input
              id="search-zone"
              type="text"
              value={zoneSearch}
              onChange={(e) => setZoneSearch(e.target.value)}
              placeholder="Ghat 12 / Gate 3"
              className={mobileInputClass}
            />
          </div>

          <button
            type="submit"
            disabled={searchMutation.isPending}
            className={primaryTealBtnClass}
          >
            <Sparkles className="w-4 h-4 mr-2" />
            {searchMutation.isPending ? "Matching with Gemini AI..." : "Search active missing reports"}
          </button>
        </form>

        <button
          type="button"
          onClick={() => setStep("FACE_SCAN")}
          className={secondaryWhiteBtnClass}
        >
          <Camera className="w-4 h-4 mr-2 text-[#087F70]" />
          Scan face instead
        </button>

        <MintNotice>
          Privacy-protected results only. Never share personal contact details publicly; escort them to a helpdesk.
        </MintNotice>

        <button
          type="button"
          onClick={() => openDirectionsFrom("SEARCH")}
          className={secondaryWhiteBtnClass}
        >
          Go to nearest helpdesk
        </button>
      </div>
    );
  }

  // Screen 10 · Public finder assistance (Default Hub)
  return (
    <div className="space-y-6">
      <div className="space-y-2.5">
        <Eyebrow>I FOUND SOMEONE</Eyebrow>
        <MobileTitle>
          You can help them
          <br />
          get home.
        </MobileTitle>
        <MobileSubtitle>Stay together in a safe, visible place.</MobileSubtitle>
      </div>

      <div className="space-y-3">
        <Link to="/scan" className={primaryTealBtnClass}>
          Scan their wristband
        </Link>
        <button
          type="button"
          onClick={() => setStep("SEARCH")}
          className={secondaryWhiteBtnClass}
        >
          No wristband? Search a description
        </button>
        <button
          type="button"
          onClick={() => setStep("FACE_SCAN")}
          className={secondaryWhiteBtnClass}
        >
          <Camera className="w-4 h-4 mr-2 text-[#087F70]" />
          Scan face (match database photos)
        </button>
      </div>

      <div className="bg-[#D9EEE5] rounded-[16px] p-5 space-y-3.5">
        <h2 className="font-heading text-[20px] font-bold text-[#132F3B]">
          Visit the nearest helpdesk
        </h2>
        <p className="text-[14px] leading-[1.52] text-[#4B5E65]">
          Trained staff can help identify the person and contact their family securely.
        </p>
        <button
          type="button"
          onClick={() => openDirectionsFrom("HUB")}
          className={secondaryWhiteBtnClass}
        >
          Find a staffed help point
        </button>
      </div>

      <p className="text-[12px] text-[#52646B]">
        Please don’t post their photo or personal details publicly.
      </p>
    </div>
  );
}
