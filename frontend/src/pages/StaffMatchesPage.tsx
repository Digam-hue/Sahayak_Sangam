import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Camera, ImageIcon, Sparkles, X } from "lucide-react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { ApiClientError } from "../api/client";
import { reviewMatchCandidate } from "../api/cases";
import {
  AiMatchResponse,
  aiIdentifyMissingReports,
  listStaffMatches,
  recomputeStaffMatches,
  searchStaffRegistrations,
  StaffRegistrationCandidate,
} from "../api/matching";
import { useAuth } from "../features/auth/AuthContext";

type MatchFlowView = "QUEUE" | "CONSENT" | "CAPTURE" | "CANDIDATES" | "NO_MATCH";

function compressPhotoFile(file: File): Promise<{ dataUrl: string; mimeType: string }> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Could not read selected image file."));
    reader.onload = () => {
      const rawUrl = typeof reader.result === "string" ? reader.result : "";
      const img = new Image();
      img.onerror = () => resolve({ dataUrl: rawUrl, mimeType: file.type || "image/jpeg" });
      img.onload = () => {
        const maxDim = 1024;
        const scale = Math.min(1, maxDim / Math.max(img.width || 1, img.height || 1));
        const w = Math.max(1, Math.round(img.width * scale));
        const h = Math.max(1, Math.round(img.height * scale));
        const canvas = document.createElement("canvas");
        canvas.width = w;
        canvas.height = h;
        const ctx = canvas.getContext("2d");
        if (!ctx) {
          resolve({ dataUrl: rawUrl, mimeType: file.type || "image/jpeg" });
          return;
        }
        ctx.drawImage(img, 0, 0, w, h);
        resolve({ dataUrl: canvas.toDataURL("image/jpeg", 0.85), mimeType: "image/jpeg" });
      };
      img.src = rawUrl;
    };
    reader.readAsDataURL(file);
  });
}

function parseApproxAge(raw: string): number | undefined {
  const nums = raw.match(/\d+/g);
  if (!nums || nums.length === 0) return undefined;
  if (nums.length === 1) return Number(nums[0]);
  return Math.round((Number(nums[0]) + Number(nums[1])) / 2);
}

export function StaffMatchesPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [searchParams] = useSearchParams();
  const photoInputRef = useRef<HTMLInputElement | null>(null);
  const galleryInputRef = useRef<HTMLInputElement | null>(null);

  const initialParam = searchParams.get("flow");
  const initialFlow: MatchFlowView =
    initialParam === "consent"
      ? "CONSENT"
      : initialParam === "no-match"
        ? "NO_MATCH"
        : initialParam === "queue"
          ? "QUEUE"
          : initialParam === "candidates"
            ? "CANDIDATES"
            : "CAPTURE";

  const [flow, setFlow] = useState<MatchFlowView>(initialFlow);
  const [statusFilter, setStatusFilter] = useState("");
  const [consentPerson, setConsentPerson] = useState("");
  const [consentNote, setConsentNote] = useState("");
  const [capturedPhotoUrl, setCapturedPhotoUrl] = useState<string | null>(null);
  const [capturedMimeType, setCapturedMimeType] = useState("image/jpeg");
  const [aiDescription, setAiDescription] = useState("");
  const [aiZone, setAiZone] = useState("");
  const [aiApproxAge, setAiApproxAge] = useState("");
  const [aiResult, setAiResult] = useState<AiMatchResponse | null>(null);
  const [aiError, setAiError] = useState<string | null>(null);

  const [regQueryName, setRegQueryName] = useState("");
  const [regAge, setRegAge] = useState("");
  const [regClothing, setRegClothing] = useState("");
  const [regResults, setRegResults] = useState<StaffRegistrationCandidate[] | null>(null);
  const [reviewErr, setReviewErr] = useState<string | null>(null);

  const isOfficerOrAdmin = user?.role === "OFFICER" || user?.role === "SUPER_ADMIN";
  const deskName = user?.helpdesks[0]?.name || "Assigned Helpdesk";

  const matchesQuery = useQuery({
    queryKey: ["staff-matches", statusFilter],
    queryFn: () => listStaffMatches(statusFilter || undefined),
  });

  const recomputeMutation = useMutation({
    mutationFn: recomputeStaffMatches,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["staff-matches"] });
    },
  });

  const regSearchMutation = useMutation({
    mutationFn: searchStaffRegistrations,
    onSuccess: (data) => setRegResults(data),
  });

  const aiMatchMutation = useMutation({
    mutationFn: aiIdentifyMissingReports,
    onSuccess: (res) => {
      setAiResult(res);
      setAiError(null);
    },
    onError: (err) => {
      setAiError(err instanceof ApiClientError ? err.message : "Gemini AI matching failed");
    },
  });

  const reviewMutation = useMutation({
    mutationFn: ({
      id,
      decision,
      reason,
    }: {
      id: string;
      decision: "ACCEPT" | "REJECT";
      reason?: string;
    }) => reviewMatchCandidate(id, { decision, reason }),
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["staff-matches"] });
      setReviewErr(null);
      if (res.case) {
        navigate(`/staff/cases?caseId=${res.case.id}`);
      }
    },
    onError: (err) => setReviewErr(err instanceof ApiClientError ? err.message : "Review failed"),
  });

  const inputClass =
    "w-full h-11 px-3.5 bg-white border border-[#D3DBD7] rounded-[10px] text-[14px] text-[#132F3B] placeholder:text-[#8E9E99]";

  const flowTabs: Array<{ key: MatchFlowView; label: string }> = [
    { key: "CAPTURE", label: "AI Face & Description Match" },
    { key: "NO_MATCH", label: "Description Search" },
    { key: "QUEUE", label: "Match Queue" },
    { key: "CONSENT", label: "Consent Checklist" },
    { key: "CANDIDATES", label: "Candidate Review" },
  ];

  async function handlePhotoSelected(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setAiError(null);
    try {
      const { dataUrl, mimeType } = await compressPhotoFile(file);
      setCapturedPhotoUrl(dataUrl);
      setCapturedMimeType(mimeType);
    } catch (err) {
      setAiError(err instanceof Error ? err.message : "Failed to load selected photo.");
    } finally {
      e.target.value = "";
    }
  }

  function runGeminiIdentification() {
    setAiError(null);
    const parsedAge = parseApproxAge(aiApproxAge);
    if (!capturedPhotoUrl && !aiDescription.trim() && parsedAge == null && !aiZone.trim()) {
      setAiError("Upload a face photo or enter a description / age / zone to search.");
      return;
    }
    aiMatchMutation.mutate({
      description: aiDescription.trim() || undefined,
      approx_age: parsedAge,
      zone: aiZone.trim() || undefined,
      image_base64: capturedPhotoUrl || undefined,
      image_mime_type: capturedPhotoUrl ? capturedMimeType : undefined,
      top_k: 10,
    });
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap gap-2">
        {flowTabs.map((tab) => {
          const active = flow === tab.key || (tab.key === "CONSENT" && flow === "CAPTURE");
          return (
            <button
              key={tab.key}
              type="button"
              onClick={() => setFlow(tab.key)}
              className={`h-9 px-3.5 rounded-lg text-[13px] font-semibold border transition ${
                active
                  ? "bg-[#132F3B] text-white border-[#132F3B]"
                  : "bg-white text-[#132F3B] border-[#D3DBD7] hover:bg-[#F7F8F4]"
              }`}
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      {/* Screen 27 · Staff consent review */}
      {flow === "CONSENT" && (
        <div className="space-y-5 max-w-[680px]">
          <div>
            <h1 className="font-heading text-[28px] font-bold text-[#132F3B]">
              Explain. Ask. Record.
            </h1>
            <p className="text-[14px] text-[#52646B] mt-1">
              Face-assisted identification is optional.
            </p>
          </div>

          <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-6 space-y-4">
            <h2 className="font-heading text-[20px] font-bold text-[#132F3B]">
              Before taking a photo
            </h2>
            <p className="text-[14px] leading-[1.52] text-[#4B5E65]">
              Explain that the photo will be compared against consented registration records to suggest possible matches. Only authorised staff can review results, and an officer must verify identity.
            </p>

            <div className="space-y-1.5">
              <label className="block text-[13px] font-medium text-[#132F3B]">
                Person providing consent
              </label>
              <input
                type="text"
                value={consentPerson}
                onChange={(e) => setConsentPerson(e.target.value)}
                placeholder="Adult pilgrim · verbal consent documented"
                className={inputClass}
              />
            </div>

            <div className="space-y-1.5">
              <label className="block text-[13px] font-medium text-[#132F3B]">
                Staff consent note
              </label>
              <input
                type="text"
                value={consentNote}
                onChange={(e) => setConsentNote(e.target.value)}
                placeholder={`Purpose explained at ${deskName}`}
                className={inputClass}
              />
            </div>

            <div className="bg-[#FFF1D9] text-[#5C4110] rounded-[12px] p-3.5 text-[13px] leading-[1.48]">
              For a child or someone unable to consent, use the approved guardian or safeguarding process. If there is no valid basis, continue without a face search.
            </div>

            <div className="space-y-2.5 pt-1">
              <button
                type="button"
                onClick={() => setFlow("CAPTURE")}
                className="w-full sm:w-auto px-6 h-11 rounded-[12px] bg-[#087F70] hover:bg-[#06695C] text-white text-[14px] font-semibold transition block"
              >
                Record consent &amp; open camera
              </button>
              <button
                type="button"
                onClick={() => setFlow("NO_MATCH")}
                className="w-full sm:w-auto px-6 h-11 rounded-[12px] border border-[#D3DBD7] bg-white hover:bg-[#F7F8F4] text-[#132F3B] text-[14px] font-semibold transition block"
              >
                Continue without face identification
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Screen 19 · Gemini AI Face Photo & Description Identification */}
      {flow === "CAPTURE" && (
        <div className="space-y-5">
          <div>
            <h1 className="font-heading text-[28px] font-bold text-[#132F3B]">
              AI Face &amp; Description Identification
            </h1>
            <p className="text-[14px] text-[#52646B] mt-1">
              Upload or snap a pilgrim&apos;s face photo and/or enter physical &amp; clothing details to match active missing child reports with Gemini AI.
            </p>
          </div>

          <input
            ref={photoInputRef}
            type="file"
            accept="image/*"
            capture="environment"
            className="hidden"
            onChange={handlePhotoSelected}
          />
          <input
            ref={galleryInputRef}
            type="file"
            accept="image/*"
            className="hidden"
            onChange={handlePhotoSelected}
          />

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 items-start">
            <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-4">
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 bg-[#D9EEE5] text-[#087F70] text-[11px] font-bold tracking-[0.06em] uppercase px-3 py-1 rounded-lg">
                  <Sparkles className="w-3.5 h-3.5" />
                  GEMINI AI VISION + DESCRIPTION
                </span>
                {capturedPhotoUrl && (
                  <button
                    type="button"
                    onClick={() => setCapturedPhotoUrl(null)}
                    className="text-[12px] font-semibold text-[#A33327] inline-flex items-center gap-1 hover:underline"
                  >
                    <X className="w-3.5 h-3.5" />
                    Remove photo
                  </button>
                )}
              </div>

              <div className="rounded-[12px] overflow-hidden border border-[#DDE3DF] bg-[#F7F8F4]">
                {capturedPhotoUrl ? (
                  <img
                    src={capturedPhotoUrl}
                    alt="Uploaded pilgrim photo"
                    className="w-full max-h-64 object-contain bg-black/5"
                  />
                ) : (
                  <div className="w-full h-44 flex items-center justify-center text-[13px] text-[#52646B] px-4 text-center">
                    No photo uploaded yet. Choose Snap Photo or Upload from Gallery below (or match by description alone).
                  </div>
                )}
              </div>

              <div className="grid grid-cols-2 gap-2.5">
                <button
                  type="button"
                  onClick={() => photoInputRef.current?.click()}
                  className="h-11 rounded-[12px] border border-[#D3DBD7] bg-white hover:bg-[#F7F8F4] text-[#132F3B] text-[13px] font-semibold inline-flex items-center justify-center gap-2 transition"
                >
                  <Camera className="w-4 h-4 text-[#087F70]" />
                  Snap Photo
                </button>
                <button
                  type="button"
                  onClick={() => galleryInputRef.current?.click()}
                  className="h-11 rounded-[12px] border border-[#D3DBD7] bg-white hover:bg-[#F7F8F4] text-[#132F3B] text-[13px] font-semibold inline-flex items-center justify-center gap-2 transition"
                >
                  <ImageIcon className="w-4 h-4 text-[#087F70]" />
                  Upload Gallery
                </button>
              </div>

              <div className="space-y-3 pt-1">
                <div className="space-y-1.5">
                  <label className="block text-[13px] font-medium text-[#132F3B]">
                    Description / clothing / identifying details
                  </label>
                  <textarea
                    rows={3}
                    value={aiDescription}
                    onChange={(e) => setAiDescription(e.target.value)}
                    placeholder="e.g. 7-year-old boy wearing yellow t-shirt and blue shorts, speaks Hindi, separated near Ganga Aarti steps..."
                    className="w-full p-3 bg-white border border-[#D3DBD7] rounded-[10px] text-[14px] text-[#132F3B] placeholder:text-[#8E9E99]"
                  />
                </div>

                <div className="grid grid-cols-2 gap-2.5">
                  <input
                    type="text"
                    value={aiApproxAge}
                    onChange={(e) => setAiApproxAge(e.target.value)}
                    placeholder="Approx age (e.g. 7)"
                    className={inputClass}
                  />
                  <input
                    type="text"
                    value={aiZone}
                    onChange={(e) => setAiZone(e.target.value)}
                    placeholder="Zone / Ghat (e.g. Ghat 12)"
                    className={inputClass}
                  />
                </div>
              </div>

              {aiError && (
                <div role="alert" className="bg-[#FCEBE7] text-[#A33327] text-[13px] rounded-[10px] p-3">
                  {aiError}
                </div>
              )}

              <button
                type="button"
                disabled={aiMatchMutation.isPending}
                onClick={runGeminiIdentification}
                className="w-full h-11 rounded-[12px] bg-[#087F70] hover:bg-[#06695C] disabled:opacity-60 text-white text-[14px] font-semibold inline-flex items-center justify-center gap-2 transition"
              >
                <Sparkles className="w-4 h-4" />
                {aiMatchMutation.isPending
                  ? "Matching with Gemini AI..."
                  : "Match missing report with Gemini AI"}
              </button>
            </div>

            <div className="space-y-4">
              {aiResult ? (
                <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 bg-[#D9EEE5] text-[#087F70] text-[11px] font-bold tracking-[0.05em] uppercase px-2.5 py-1 rounded-lg">
                      GEMINI AI · {aiResult.model_used}
                    </span>
                    <span className="text-[12px] text-[#52646B]">
                      Checked {aiResult.total_active_reports} active missing reports
                    </span>
                  </div>

                  <div className="bg-[#F7F8F4] border border-[#DDE3DF] rounded-[12px] p-3.5 text-[13px] text-[#132F3B]">
                    <div className="text-[11px] font-bold uppercase tracking-[0.05em] text-[#52646B] mb-1">
                      AI Extracted Summary
                    </div>
                    {aiResult.extracted_summary}
                  </div>

                  {aiResult.matches.length === 0 ? (
                    <div className="text-[13px] text-[#52646B] py-3">
                      No active missing child/pilgrim reports matched this photo or description.
                    </div>
                  ) : (
                    <div className="space-y-3">
                      {aiResult.matches.map((m, idx) => (
                        <div
                          key={m.missing_report_id}
                          className={`rounded-[12px] p-4 space-y-2.5 bg-[#FFFDFC] ${
                            idx === 0 ? "border-2 border-[#087F70]" : "border border-[#DDE3DF]"
                          }`}
                        >
                          <div className="flex flex-wrap items-start justify-between gap-2">
                            <div>
                              <div className="font-mono text-[12px] font-bold text-[#087F70] flex flex-wrap items-center gap-2">
                                {idx === 0 && (
                                  <span className="px-2 py-0.5 rounded bg-[#087F70] text-white text-[10px] font-bold uppercase tracking-wider">
                                    MOST PROBABLE
                                  </span>
                                )}
                                <span>
                                  {m.report_ref}
                                  {m.qr_tag_ref ? ` · QR ${m.qr_tag_ref}` : ""}
                                </span>
                              </div>
                              <h3 className="font-heading text-[18px] font-bold text-[#132F3B]">
                                {m.subject_name || "Registered Pilgrim"}
                              </h3>
                              <div className="text-[12px] text-[#52646B]">
                                {m.approx_age != null ? `Age ${m.approx_age}` : "Age unknown"}
                                {m.gender ? ` · ${m.gender}` : ""} · Last seen: {m.last_seen_zone}
                                {m.last_found_zone ? ` · Found: ${m.last_found_zone}` : ""}
                              </div>
                            </div>
                            <span
                              className={`px-2.5 py-1 rounded-full text-[11px] font-bold uppercase ${
                                m.score >= 75
                                  ? "bg-[#D9EEE5] text-[#087F70]"
                                  : m.score >= 45
                                    ? "bg-[#FFF1D9] text-[#5C4110]"
                                    : "bg-[#EEF1EF] text-[#52646B]"
                              }`}
                            >
                              {m.score}% · {m.confidence}
                            </span>
                          </div>

                          {m.clothing_desc && (
                            <div className="text-[13px] text-[#4B5E65]">
                              <strong>Clothing:</strong> {m.clothing_desc}
                            </div>
                          )}

                          <div className="text-[13px] text-[#132F3B] bg-[#F7F8F4] rounded-[8px] p-2.5">
                            <strong>AI Match Reason:</strong> {m.reason}
                          </div>

                          {m.matched_signals.length > 0 && (
                            <div className="flex flex-wrap gap-1.5">
                              {m.matched_signals.map((sig) => (
                                <span
                                  key={sig}
                                  className="px-2 py-0.5 rounded bg-[#D9EEE5]/70 text-[#087F70] text-[11px] font-semibold"
                                >
                                  {sig}
                                </span>
                              ))}
                            </div>
                          )}

                          {m.conflicts.length > 0 && (
                            <div className="text-[12px] text-[#A33327]">
                              Conflicts to check: {m.conflicts.join(", ")}
                            </div>
                          )}

                          {(m.guardian_name || m.guardian_phone) && (
                            <div className="text-[13px] text-[#132F3B] bg-[#D9EEE5]/60 rounded-[8px] px-3 py-2">
                              <strong>Guardian:</strong> {m.guardian_name || "Registered Guardian"}
                              {m.guardian_phone ? ` · ${m.guardian_phone}` : ""}
                            </div>
                          )}

                          <button
                            type="button"
                            onClick={() => navigate(`/staff/cases?missingId=${m.missing_report_id}`)}
                            className="w-full h-10 rounded-[10px] bg-[#132F3B] hover:bg-[#087F70] text-white text-[13px] font-semibold transition"
                          >
                            {idx === 0
                              ? "Open most probable report & update location →"
                              : "Open missing case report →"}
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ) : (
                <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-4">
                  <h2 className="font-heading text-[20px] font-bold text-[#132F3B]">
                    How Gemini AI identification works
                  </h2>
                  <ol className="text-[14px] leading-[1.6] text-[#4B5E65] list-decimal list-inside space-y-1.5">
                    <li>Record verbal/guardian consent at the helpdesk.</li>
                    <li>Upload a clear face photo (Snap Photo / Upload Gallery) and/or type clothing &amp; age description.</li>
                    <li>Gemini AI compares visual &amp; text traits against all active missing reports in PostgreSQL.</li>
                    <li>Verify parent identity before handover on the case report screen.</li>
                  </ol>

                  <div className="bg-[#FFF1D9] text-[#5C4110] rounded-[12px] p-3.5 text-[13px]">
                    AI results suggest ranked candidates for staff review; only verified parent/guardian checks authorise handover.
                  </div>

                  <p className="text-[13px] font-semibold text-[#132F3B]">
                    Consent basis: {consentPerson || `Staff-assisted search by ${user?.full_name} at ${deskName}`}
                  </p>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Screen 20 · Face match candidates */}
      {flow === "CANDIDATES" && (
        <div className="space-y-5">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <div>
              <h1 className="font-heading text-[28px] font-bold text-[#132F3B]">
                Review possible matches
              </h1>
              <p className="text-[14px] text-[#52646B] mt-1">
                Explainable match candidates · human verification required
              </p>
            </div>
            <span className="px-3.5 py-1.5 rounded-lg bg-[#FCEBE7] text-[#A33327] text-[11px] font-bold tracking-[0.05em] uppercase self-start">
              HUMAN REVIEW REQUIRED
            </span>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 items-start">
            <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-3">
              {capturedPhotoUrl ? (
                <img
                  src={capturedPhotoUrl}
                  alt="Desk capture reference"
                  className="w-full h-56 object-cover rounded-[12px]"
                />
              ) : (
                <div className="w-full h-40 bg-[#F7F8F4] border border-[#DDE3DF] rounded-[12px] flex items-center justify-center text-[13px] text-[#52646B] text-center px-3">
                  Live database match review
                </div>
              )}
              <div className="font-heading text-[16px] font-bold text-[#132F3B]">
                Captured at {deskName}
              </div>
              <p className="text-[13px] text-[#52646B]">
                {consentNote || "Consented capture · ready for staff review"}
              </p>
            </div>

            <div className="lg:col-span-2 space-y-4">
              {matchesQuery.data && matchesQuery.data.length === 0 ? (
                <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-6 space-y-3">
                  <p className="text-[14px] text-[#4B5E65]">
                    No match candidates exceeded the review threshold yet.
                  </p>
                  <button
                    type="button"
                    onClick={() => setFlow("NO_MATCH")}
                    className="h-11 px-5 rounded-[12px] bg-[#087F70] text-white text-[14px] font-semibold"
                  >
                    No reliable match · continue manually
                  </button>
                </div>
              ) : (
                matchesQuery.data?.map((m, idx) => (
                  <div
                    key={m.id}
                    className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-4"
                  >
                    <div className="flex items-start gap-4">
                      <div className="w-16 h-16 rounded-full bg-[#D9EEE5] text-[#087F70] font-heading font-bold text-[18px] flex items-center justify-center shrink-0">
                        {(m.missing_subject_name || m.found_observed_name || "MR").slice(0, 2).toUpperCase()}
                      </div>
                      <div className="space-y-1">
                        <span className="inline-block bg-[#D9EEE5] text-[#087F70] text-[11px] font-bold tracking-[0.05em] uppercase px-2.5 py-0.5 rounded">
                          CANDIDATE {idx + 1} · {m.status}
                        </span>
                        <h2 className="font-heading text-[20px] font-bold text-[#132F3B]">
                          {m.missing_subject_name || m.found_observed_name || m.missing_report_ref}
                        </h2>
                        <div className="text-[13px] text-[#52646B]">
                          Missing {m.missing_report_ref} ↔ Found {m.found_report_ref} · Zone: {m.missing_zone} / {m.found_zone}
                        </div>
                        <div className="text-[13px] font-semibold text-[#087F70]">
                          Score {Math.round(m.score)}% · Evidence coverage {Math.round(m.evidence_coverage * 100)}%
                        </div>
                      </div>
                    </div>

                    <div className="space-y-1">
                      <div className="text-[14px] font-bold text-[#132F3B]">
                        Why this candidate appears
                      </div>
                      <p className="text-[13px] text-[#4B5E65]">
                        Matched fields: {m.matched_fields.join(", ") || "zone & timing"}.
                        {m.conflicting_fields.length > 0
                          ? ` Conflicts requiring manual review: ${m.conflicting_fields.join(", ")}.`
                          : " These signals need staff review."}
                      </p>
                    </div>

                    <div className="bg-[#FFF1D9] text-[#5C4110] rounded-[12px] p-3 text-[13px]">
                      A similarity score is not a probability of identity. Look-alikes, poor images and model errors can produce incorrect suggestions.
                    </div>

                    {reviewErr && (
                      <div className="text-sm text-[#A33327]">{reviewErr}</div>
                    )}

                    {isOfficerOrAdmin && (m.status === "SUGGESTED" || m.status === "CLAIMED") && (
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <button
                          type="button"
                          onClick={() =>
                            reviewMutation.mutate({
                              id: m.id,
                              decision: "ACCEPT",
                              reason: "Accepted for officer identity review",
                            })
                          }
                          className="h-11 rounded-[12px] bg-[#087F70] hover:bg-[#06695C] text-white text-[14px] font-semibold"
                        >
                          Review identity &amp; relationship
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            reviewMutation.mutate({
                              id: m.id,
                              decision: "REJECT",
                              reason: "Rejected after officer comparison",
                            })
                          }
                          className="h-11 rounded-[12px] border border-[#D3DBD7] bg-white hover:bg-[#F7F8F4] text-[#132F3B] text-[14px] font-semibold"
                        >
                          Reject this suggestion
                        </button>
                      </div>
                    )}

                    <button
                      type="button"
                      onClick={() => setFlow("NO_MATCH")}
                      className="w-full h-11 rounded-[12px] border border-[#D3DBD7] bg-white hover:bg-[#F7F8F4] text-[#132F3B] text-[14px] font-semibold"
                    >
                      No reliable match · continue manually
                    </button>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}

      {/* Screen 26 · No reliable face match */}
      {flow === "NO_MATCH" && (
        <div className="space-y-5">
          <div>
            <h1 className="font-heading text-[28px] font-bold text-[#132F3B]">
              No reliable face match
            </h1>
            <p className="text-[14px] text-[#52646B] mt-1">
              A missing candidate does not mean the person is unregistered.
            </p>
          </div>

          <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-6 space-y-4">
            <span className="inline-block bg-[#D9EEE5] text-[#087F70] text-[11px] font-bold tracking-[0.06em] uppercase px-3 py-1 rounded-lg">
              CONTINUE WITH STAFF ASSISTANCE
            </span>
            <h2 className="font-heading text-[20px] font-bold text-[#132F3B]">
              Keep the found-person record open
            </h2>
            <p className="text-[14px] text-[#52646B]">
              Use age, clothing, language, location and the person’s account. New missing reports can be linked later.
            </p>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                regSearchMutation.mutate({
                  query_name: regQueryName || undefined,
                  approx_age: parseApproxAge(regAge),
                  clothing_desc: regClothing || undefined,
                });
                const combinedDesc = [regQueryName, regClothing, regAge ? `approx age ${regAge}` : ""]
                  .filter(Boolean)
                  .join(", ");
                if (combinedDesc) {
                  aiMatchMutation.mutate({
                    description: combinedDesc,
                    approx_age: parseApproxAge(regAge),
                    top_k: 10,
                  });
                }
              }}
              className="space-y-4"
            >
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div className="space-y-1.5">
                  <label className="block text-[13px] font-medium text-[#132F3B]">
                    Approximate age
                  </label>
                  <input
                    type="text"
                    value={regAge}
                    onChange={(e) => setRegAge(e.target.value)}
                    placeholder="60–70"
                    className={inputClass}
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="block text-[13px] font-medium text-[#132F3B]">
                    Clothing
                  </label>
                  <input
                    type="text"
                    value={regClothing}
                    onChange={(e) => setRegClothing(e.target.value)}
                    placeholder="Blue sari"
                    className={inputClass}
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="block text-[13px] font-medium text-[#132F3B]">
                    Name / Language
                  </label>
                  <input
                    type="text"
                    value={regQueryName}
                    onChange={(e) => setRegQueryName(e.target.value)}
                    placeholder="Telugu or name"
                    className={inputClass}
                  />
                </div>
              </div>

              <div className="space-y-2.5 max-w-[360px]">
                <button
                  type="submit"
                  className="w-full h-11 rounded-[12px] bg-[#087F70] hover:bg-[#06695C] text-white text-[14px] font-semibold"
                >
                  Search descriptions
                </button>
                <button
                  type="button"
                  onClick={() => setFlow("CAPTURE")}
                  className="w-full h-11 rounded-[12px] border border-[#D3DBD7] bg-white hover:bg-[#F7F8F4] text-[#132F3B] text-[14px] font-semibold"
                >
                  Retake face photo with consent
                </button>
              </div>
            </form>

            {aiResult && (
              <div className="space-y-2 pt-3 border-t border-[#EAEEEA]">
                <div className="flex items-center justify-between gap-2">
                  <div className="text-[13px] font-bold text-[#087F70]">
                    Gemini AI Missing Report Matches ({aiResult.model_used})
                  </div>
                  <span className="text-[12px] text-[#52646B]">{aiResult.extracted_summary}</span>
                </div>
                {aiResult.matches.length === 0 ? (
                  <p className="text-[13px] text-[#52646B]">
                    No active missing reports matched that description via Gemini AI.
                  </p>
                ) : (
                  aiResult.matches.map((m) => (
                    <div
                      key={m.missing_report_id}
                      className="border border-[#DDE3DF] rounded-[12px] p-3.5 text-[13px] flex flex-wrap justify-between items-center gap-3"
                    >
                      <div>
                        <strong className="text-[#132F3B]">
                          {m.subject_name || "Pilgrim"} ({m.report_ref})
                        </strong>{" "}
                        · Age: {m.approx_age ?? "?"} · Zone: {m.last_seen_zone}
                        <div className="text-[#52646B]">{m.reason}</div>
                        {(m.guardian_name || m.guardian_phone) && (
                          <div className="text-[12px] text-[#087F70]">
                            Guardian: {m.guardian_name || "Registered"}{" "}
                            {m.guardian_phone ? `· ${m.guardian_phone}` : ""}
                          </div>
                        )}
                      </div>
                      <div className="flex items-center gap-2">
                        <span className="px-2.5 py-1 rounded-lg bg-[#D9EEE5] text-[#087F70] font-semibold">
                          Score {m.score}%
                        </span>
                        <button
                          type="button"
                          onClick={() => navigate(`/staff/cases?missingId=${m.missing_report_id}`)}
                          className="h-9 px-3 rounded-lg bg-[#132F3B] text-white text-[12px] font-semibold"
                        >
                          Open report →
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            )}

            {regResults && (
              <div className="space-y-2 pt-2 border-t border-[#EAEEEA]">
                {regResults.length === 0 ? (
                  <p className="text-[13px] text-[#52646B]">
                    No matching registered members found yet. Keep the found report open for later matching.
                  </p>
                ) : (
                  regResults.map((r) => (
                    <div
                      key={r.member_id}
                      className="border border-[#DDE3DF] rounded-[12px] p-3.5 text-[13px] flex justify-between items-center"
                    >
                      <div>
                        <strong className="text-[#132F3B]">{r.full_name}</strong> ({r.family_ref}) · Age: {r.approx_age ?? "?"} · Band: {r.active_tag_ref || "None"}
                        <div className="text-[#52646B]">{r.event_clothing}</div>
                      </div>
                      <span className="px-2.5 py-1 rounded-lg bg-[#D9EEE5] text-[#087F70] font-semibold">
                        Score {Math.round(r.score)}%
                      </span>
                    </div>
                  ))
                )}
              </div>
            )}
          </div>

          <div className="bg-[#FFF1D9] text-[#5C4110] rounded-[12px] px-4 py-3 text-[13px]">
            If the image is blurred, poorly lit or shows more than one face, retake it. Do not lower the match threshold just to obtain a result.
          </div>
        </div>
      )}

      {/* Full Explainable Match Queue (Default / Operational List) */}
      {flow === "QUEUE" && (
        <div className="space-y-5">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <div>
              <h1 className="font-heading text-[28px] font-bold text-[#132F3B]">
                Explainable matching &amp; identification
              </h1>
              <p className="text-[14px] text-[#52646B] mt-1">
                Review missing-to-found candidates, parent claims, and consented photo identification.
              </p>
            </div>
            <button
              type="button"
              onClick={() => recomputeMutation.mutate()}
              disabled={recomputeMutation.isPending}
              className="px-5 h-11 rounded-[12px] bg-[#087F70] hover:bg-[#06695C] text-white text-[14px] font-semibold shrink-0"
            >
              {recomputeMutation.isPending ? "Recomputing..." : "Recompute matches"}
            </button>
          </div>

          <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="font-heading text-[18px] font-bold text-[#132F3B]">
                Report match candidates
              </h2>
              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                className="h-10 px-3 bg-white border border-[#D3DBD7] rounded-[10px] text-[13px]"
              >
                <option value="">All candidate statuses</option>
                <option value="CLAIMED">Parent claimed (Priority)</option>
                <option value="SUGGESTED">Suggested</option>
                <option value="ACCEPTED">Accepted</option>
                <option value="REJECTED">Rejected</option>
              </select>
            </div>

            {matchesQuery.isSuccess && matchesQuery.data.length === 0 && (
              <p className="text-[14px] text-[#52646B]">No match candidates found yet.</p>
            )}

            <div className="space-y-3">
              {matchesQuery.data?.map((m) => (
                <div
                  key={m.id}
                  className="border border-[#DDE3DF] rounded-[14px] p-4 space-y-2.5 text-[13px]"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="font-heading font-bold text-[16px] text-[#132F3B]">
                      {m.missing_report_ref} ({m.missing_subject_name || "Unknown"}) ↔ {m.found_report_ref} ({m.found_observed_name || "Unknown"})
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="px-2.5 py-1 rounded-lg bg-[#D9EEE5] text-[#087F70] font-semibold text-xs">
                        Score {Math.round(m.score)}% · Coverage {Math.round(m.evidence_coverage * 100)}%
                      </span>
                      <span className="px-2.5 py-1 rounded-lg bg-[#F7F8F4] text-[#132F3B] font-semibold text-xs border border-[#DDE3DF]">
                        {m.status}
                      </span>
                    </div>
                  </div>

                  <div className="text-[#52646B]">
                    Missing zone: {m.missing_zone} · Found zone: {m.found_zone} · Custody: {m.found_custody_status}
                  </div>
                  <div className="text-[#087F70] font-medium">
                    Matched fields: {m.matched_fields.join(", ") || "none"}
                  </div>

                  {m.conflicting_fields.length > 0 && (
                    <div className="bg-[#FFF1D9] text-[#5C4110] rounded-[10px] p-2.5">
                      Conflicts requiring manual officer review: {m.conflicting_fields.join(", ")}
                    </div>
                  )}

                  {m.claims.length > 0 && (
                    <div className="bg-[#D9EEE5] text-[#132F3B] rounded-[10px] p-2.5">
                      <strong>Parent claim:</strong> {m.claims[0].claim_notes || "Guardian selected this candidate"} ({m.claims[0].status})
                    </div>
                  )}

                  {isOfficerOrAdmin && (m.status === "SUGGESTED" || m.status === "CLAIMED") && (
                    <div className="flex flex-wrap gap-2 pt-1">
                      <button
                        type="button"
                        onClick={() =>
                          reviewMutation.mutate({
                            id: m.id,
                            decision: "ACCEPT",
                            reason: "Accepted for verification",
                          })
                        }
                        className="px-4 h-10 rounded-[10px] bg-[#087F70] hover:bg-[#06695C] text-white text-[13px] font-semibold"
                      >
                        Accept &amp; create case
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          reviewMutation.mutate({
                            id: m.id,
                            decision: "REJECT",
                            reason: "Rejected after officer comparison",
                          })
                        }
                        className="px-4 h-10 rounded-[10px] border border-[#D3DBD7] bg-white hover:bg-[#FCEBE7] text-[#A33327] text-[13px] font-semibold"
                      >
                        Reject match
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
