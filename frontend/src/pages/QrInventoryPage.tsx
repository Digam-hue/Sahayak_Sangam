import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Printer, QrCode, RotateCcw, UserPlus, Users } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import QRCode from "qrcode";
import { ApiClientError } from "../api/client";
import {
  createQrBatch,
  FamilyItem,
  fetchStaffQrInventorySummary,
  listQrBatches,
  PublicTagScanResponse,
  QrBatchGenerated,
  replaceQrTag,
  staffAssistedRegistration,
  staffLookupTag,
} from "../api/qrFamily";
import { extractTagTokenOrRef, QrScannerInput } from "../components/QrScannerInput";
import { useAuth } from "../features/auth/AuthContext";
import { compressImageFileToBase64 } from "../utils/imageResize";

type QrPageView = "INVENTORY" | "REGISTER" | "BATCH_READY" | "REPLACE";

function QrCanvasImage({ value }: { value: string }) {
  const [dataUrl, setDataUrl] = useState("");
  useEffect(() => {
    QRCode.toDataURL(value, { width: 120, margin: 1 }).then(setDataUrl).catch(() => {});
  }, [value]);
  return dataUrl ? <img src={dataUrl} alt="QR wristband code" className="w-28 h-28" /> : null;
}

export function QrInventoryPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();

  const initialView: QrPageView =
    searchParams.get("view") === "register" ? "REGISTER" : "INVENTORY";
  const [view, setView] = useState<QrPageView>(initialView);

  useEffect(() => {
    if (searchParams.get("view") === "register") {
      setView("REGISTER");
    }
  }, [searchParams]);

  const summaryQuery = useQuery({
    queryKey: ["staff-qr-summary"],
    queryFn: fetchStaffQrInventorySummary,
  });

  const canManageBatches = user?.role === "SUPER_ADMIN" || user?.role === "REG_OPERATOR";
  const batchesQuery = useQuery({
    queryKey: ["qr-batches"],
    queryFn: listQrBatches,
    enabled: canManageBatches,
  });

  const [eventId, setEventId] = useState("");
  const [batchCode, setBatchCode] = useState("SS26");
  const [packCount, setPackCount] = useState(15);
  const [packSize, setPackSize] = useState(1);
  const [showBatchForm, setShowBatchForm] = useState(false);
  const [generatedBatch, setGeneratedBatch] = useState<QrBatchGenerated | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [lookupInput, setLookupInput] = useState("");
  const [lookupResult, setLookupResult] = useState<PublicTagScanResponse | null>(null);

  // Screen 28 · Staff family registration (Parent scan first, then Add Member under same family_id)
  const [assistGuardian, setAssistGuardian] = useState("");
  const [assistPhone, setAssistPhone] = useState("");
  const [assistMember, setAssistMember] = useState("");
  const [assistAge, setAssistAge] = useState("");
  const [assistDetails, setAssistDetails] = useState("");
  const [assistLang, setAssistLang] = useState("en");
  const [assistRel, setAssistRel] = useState("Child");
  const [assistRef, setAssistRef] = useState("");
  const [assistSuccess, setAssistSuccess] = useState<string | null>(null);
  const [parentScanResult, setParentScanResult] = useState<PublicTagScanResponse | null>(null);
  const [parentLookupBusy, setParentLookupBusy] = useState(false);
  const [activeStaffFamily, setActiveStaffFamily] = useState<FamilyItem | null>(null);
  const [activeGuardianName, setActiveGuardianName] = useState("");
  const [showAddMemberPanel, setShowAddMemberPanel] = useState(false);
  const [memberQrRaw, setMemberQrRaw] = useState("");
  const [assistPhotoBase64, setAssistPhotoBase64] = useState<string | null>(null);
  const [assistPhotoName, setAssistPhotoName] = useState<string | null>(null);

  // Screen 30 · Replace wristband
  const [replaceLookupRef, setReplaceLookupRef] = useState("");
  const [replaceMemberId, setReplaceMemberId] = useState("");
  const [replaceMemberLabel, setReplaceMemberLabel] = useState("");
  const [replaceNewRef, setReplaceNewRef] = useState("");
  const [replaceReason, setReplaceReason] = useState("Original wristband lost");
  const [replaceSuccess, setReplaceSuccess] = useState<string | null>(null);

  useEffect(() => {
    if (!eventId && summaryQuery.data?.event_id) {
      setEventId(summaryQuery.data.event_id);
    }
  }, [eventId, summaryQuery.data?.event_id]);

  function parseRefOrToken(raw: string): { printable_ref?: string; token?: string; clean: string } {
    const clean = extractTagTokenOrRef(raw);
    const isRef = /^[A-Z0-9]+-(?:P\d+-)?\d+$/i.test(clean);
    return {
      clean,
      printable_ref: isRef ? clean.toUpperCase() : undefined,
      token: isRef ? undefined : clean,
    };
  }

  async function handleParentQrDetected(raw: string) {
    const clean = extractTagTokenOrRef(raw);
    if (!clean) {
      setErrorMsg("Enter or scan a valid QR wristband reference or URL.");
      return;
    }
    setAssistRef(clean);
    setAssistSuccess(null);
    setErrorMsg(null);
    setParentLookupBusy(true);
    try {
      const res = await staffLookupTag(clean);
      setParentScanResult(res);
      if (res.viewer_scope === "UNAVAILABLE") {
        setErrorMsg(res.guidance_message || "This QR tag is unavailable or revoked.");
      }
    } catch (err) {
      setParentScanResult(null);
      setErrorMsg(err instanceof ApiClientError ? err.message : "Could not verify QR wristband.");
    } finally {
      setParentLookupBusy(false);
    }
  }

  function resetStaffFamilyFlow() {
    setActiveStaffFamily(null);
    setActiveGuardianName("");
    setParentScanResult(null);
    setAssistRef("");
    setAssistGuardian("");
    setAssistPhone("");
    setAssistMember("");
    setAssistAge("");
    setAssistDetails("");
    setAssistLang("en");
    setAssistRel("Child");
    setShowAddMemberPanel(false);
    setMemberQrRaw("");
    setAssistPhotoBase64(null);
    setAssistPhotoName(null);
    setAssistSuccess(null);
    setErrorMsg(null);
  }

  const generateMutation = useMutation({
    mutationFn: createQrBatch,
    onSuccess: (data) => {
      setGeneratedBatch(data);
      queryClient.invalidateQueries({ queryKey: ["qr-batches"] });
      queryClient.invalidateQueries({ queryKey: ["staff-qr-summary"] });
      setShowBatchForm(false);
      setErrorMsg(null);
      setView("BATCH_READY");
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Batch generation failed");
    },
  });

  const assistMutation = useMutation({
    mutationFn: staffAssistedRegistration,
    onSuccess: (data, variables) => {
      queryClient.invalidateQueries({ queryKey: ["staff-qr-summary"] });
      setActiveStaffFamily(data.family);
      setActiveGuardianName((prev) => variables.guardian_name || prev);
      setAssistSuccess(
        variables.family_id
          ? `Added ${data.member.full_name} (${data.tag_ref}) to Family ${data.family.family_ref}.`
          : `Registered parent & opened Family ${data.family.family_ref} (Wristband ${data.tag_ref}).`
      );
      setAssistMember("");
      setAssistAge("");
      setAssistDetails("");
      setMemberQrRaw("");
      setAssistPhotoBase64(null);
      setAssistPhotoName(null);
      setShowAddMemberPanel(false);
      setErrorMsg(null);
    },
    onError: (err) => {
      setAssistSuccess(null);
      setErrorMsg(err instanceof ApiClientError ? err.message : "Assisted registration failed");
    },
  });

  const replaceMutation = useMutation({
    mutationFn: replaceQrTag,
    onSuccess: (member) => {
      queryClient.invalidateQueries({ queryKey: ["staff-qr-summary"] });
      setReplaceSuccess(
        `Wristband replaced for ${member.full_name}. New active band: ${member.active_tag_ref}.`
      );
      setErrorMsg(null);
      setReplaceLookupRef("");
      setReplaceMemberId("");
      setReplaceMemberLabel("");
      setReplaceNewRef("");
      setView("INVENTORY");
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Replacement failed");
    },
  });

  const handleLookup = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    try {
      const res = await staffLookupTag(lookupInput);
      setLookupResult(res);
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Tag lookup failed");
    }
  };

  const handleLoadMemberForReplace = async () => {
    setErrorMsg(null);
    try {
      const res = await staffLookupTag(replaceLookupRef);
      if (!res.member) {
        setErrorMsg("No active member found on that wristband reference.");
        return;
      }
      setReplaceMemberId(res.member.id);
      setReplaceMemberLabel(`${res.family_ref || "Family"} · ${res.member.full_name}`);
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Could not look up old wristband");
    }
  };

  const summary = summaryQuery.data;
  const assignedTags = summary?.tags.filter((t) => t.status === "ASSIGNED") ?? [];
  const availableTags = summary?.tags.filter((t) => t.status === "UNASSIGNED") ?? [];
  const canRegisterStaff =
    user?.role === "VOLUNTEER" ||
    user?.role === "REG_OPERATOR" ||
    user?.role === "HELPDESK_MANAGER" ||
    user?.role === "OFFICER" ||
    user?.role === "SUPER_ADMIN";

  const inputClass =
    "w-full h-11 px-3.5 bg-white border border-[#D3DBD7] rounded-[10px] text-[14px] text-[#132F3B] placeholder:text-[#8E9E99]";

  // Screen 29 · QR print batch ready
  if (view === "BATCH_READY" && generatedBatch) {
    const allTags = generatedBatch.packs.flatMap((p) => p.tags);
    const firstRef = allTags[0]?.printable_ref || `${generatedBatch.batch_code}-001`;
    const lastRef = allTags[allTags.length - 1]?.printable_ref || firstRef;

    return (
      <div className="space-y-6">
        <div>
          <h1 className="font-heading text-[28px] font-bold text-[#132F3B]">
            Print batch {generatedBatch.batch_code}
          </h1>
          <p className="text-[14px] text-[#52646B] mt-1">
            {generatedBatch.tag_count} unassigned wristbands · prepared for registration desks.
          </p>
        </div>

        <div className="bg-[#D9EEE5] rounded-[16px] p-6 space-y-4">
          <span className="inline-block bg-white text-[#087F70] text-[11px] font-bold tracking-[0.06em] uppercase px-3 py-1 rounded-lg">
            READY TO PRINT
          </span>
          <div className="font-heading text-[28px] font-bold text-[#132F3B]">
            {firstRef} — {lastRef}
          </div>
          <p className="text-[14px] text-[#4B5E65]">
            {allTags.length} individual QR bands + printable sheet + inventory manifest.
          </p>
          <div className="flex flex-wrap gap-3 pt-1">
            <button
              type="button"
              onClick={() => setView("INVENTORY")}
              className="px-6 h-11 rounded-[12px] bg-[#087F70] hover:bg-[#06695C] text-white text-[14px] font-semibold"
            >
              Return to QR inventory
            </button>
            <button
              type="button"
              onClick={() => window.print()}
              className="inline-flex items-center gap-2 px-5 h-11 rounded-[12px] bg-white border border-[#D3DBD7] text-[#132F3B] text-[14px] font-semibold"
            >
              <Printer className="w-4 h-4" />
              Print wristband sheet
            </button>
          </div>
        </div>

        <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-6 space-y-2">
          <h2 className="font-heading text-[20px] font-bold text-[#132F3B]">
            Generate first. Assign at registration.
          </h2>
          <p className="text-[14px] text-[#4B5E65]">
            Every code carries a unique random token. An inventory row exists before printing. Assigning a band links it to one member; filenames are only operator references.
          </p>
        </div>

        <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-4">
          <div className="grid grid-cols-2 sm:grid-cols-4 md:grid-cols-5 gap-3">
            {allTags.map((t) => (
              <div
                key={t.id}
                className="border border-dashed border-[#D3DBD7] rounded-[12px] p-3 flex flex-col items-center text-center gap-1.5"
              >
                <QrCanvasImage value={t.qr_url} />
                <span className="text-xs font-mono font-bold text-[#132F3B]">
                  {t.printable_ref}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    );
  }

  // Screen 30 · Replace wristband
  if (view === "REPLACE") {
    return (
      <div className="space-y-6 max-w-[680px]">
        <div>
          <h1 className="font-heading text-[28px] font-bold text-[#132F3B]">
            Replace a lost wristband
          </h1>
          <p className="text-[14px] text-[#52646B] mt-1">
            {replaceMemberLabel || "Select or look up the member whose wristband needs replacement."}
          </p>
        </div>

        {errorMsg && (
          <div role="alert" className="bg-[#FCEBE7] text-[#A33327] text-sm rounded-[12px] p-3.5">
            {errorMsg}
          </div>
        )}

        <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-6 space-y-4">
          <span className="inline-block bg-[#FCEBE7] text-[#A33327] text-[11px] font-bold tracking-[0.06em] uppercase px-3 py-1 rounded-lg">
            REVIEW BEFORE CONFIRMING
          </span>

          {assignedTags.length > 0 && (
            <div className="space-y-1.5">
              <label className="block text-[13px] font-medium text-[#132F3B]">
                Select member with active band
              </label>
              <select
                value={replaceMemberId}
                onChange={(e) => {
                  const chosen = assignedTags.find((t) => t.member_id === e.target.value);
                  setReplaceMemberId(e.target.value);
                  if (chosen) {
                    setReplaceLookupRef(chosen.printable_ref);
                    setReplaceMemberLabel(`${chosen.family_ref || ""} · ${chosen.member_name || ""}`);
                  }
                }}
                className={inputClass}
              >
                <option value="">Choose assigned wristband...</option>
                {assignedTags.map((t) => (
                  <option key={t.id} value={t.member_id || ""}>
                    {t.printable_ref} — {t.member_name} ({t.family_ref})
                  </option>
                ))}
              </select>
            </div>
          )}

          <div className="space-y-1.5">
            <label className="block text-[13px] font-medium text-[#132F3B]">
              Or lookup old wristband ref
            </label>
            <div className="flex gap-2">
              <input
                type="text"
                value={replaceLookupRef}
                onChange={(e) => setReplaceLookupRef(e.target.value)}
                placeholder="IND-001"
                className={`${inputClass} uppercase`}
              />
              <button
                type="button"
                onClick={handleLoadMemberForReplace}
                className="px-4 h-11 rounded-[10px] border border-[#D3DBD7] text-[13px] font-semibold shrink-0"
              >
                Find
              </button>
            </div>
          </div>

          <div className="font-heading text-[22px] font-bold text-[#132F3B] space-y-0.5 pt-1">
            <div>Old band: {replaceLookupRef || "Not selected"}</div>
            <div>New band: {replaceNewRef || "Select below"}</div>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!replaceMemberId) {
                setErrorMsg("Please select or look up the member first.");
                return;
              }
              const trimmed = replaceNewRef.trim();
              const isRef = /^[A-Z0-9]+-(?:P\d+-)?\d+$/i.test(trimmed);
              replaceMutation.mutate({
                member_id: replaceMemberId,
                new_token: isRef ? undefined : trimmed,
                new_printable_ref: isRef ? trimmed : undefined,
                reason: replaceReason,
              });
            }}
            className="space-y-4"
          >
            <div className="space-y-1.5">
              <label className="block text-[13px] font-medium text-[#132F3B]">
                New unassigned wristband
              </label>
              <input
                type="text"
                required
                value={replaceNewRef}
                onChange={(e) => setReplaceNewRef(e.target.value)}
                placeholder={availableTags[0]?.printable_ref || "IND-012"}
                className={`${inputClass} uppercase`}
              />
            </div>

            <div className="space-y-1.5">
              <label className="block text-[13px] font-medium text-[#132F3B]">Reason</label>
              <input
                type="text"
                required
                value={replaceReason}
                onChange={(e) => setReplaceReason(e.target.value)}
                placeholder="Original wristband lost"
                className={inputClass}
              />
            </div>

            <div className="bg-[#FFF1D9] text-[#5C4110] rounded-[12px] p-3.5 text-[13px]">
              Confirm the member and scan the new physical band. The old token will be revoked, and staff will see the replacement in the audit trail.
            </div>

            <div className="space-y-2.5">
              <button
                type="submit"
                disabled={replaceMutation.isPending}
                className="w-full h-11 rounded-[12px] bg-[#087F70] hover:bg-[#06695C] disabled:opacity-60 text-white text-[14px] font-semibold"
              >
                {replaceMutation.isPending ? "Replacing..." : "Confirm replacement"}
              </button>
              <button
                type="button"
                onClick={() => setView("INVENTORY")}
                className="w-full h-11 rounded-[12px] border border-[#D3DBD7] bg-white hover:bg-[#F7F8F4] text-[#132F3B] text-[14px] font-semibold"
              >
                Cancel replacement
              </button>
            </div>
          </form>
        </div>
      </div>
    );
  }

  // Screen 28 · Staff family registration (Parent scan first -> Add member under same family_id)
  if (view === "REGISTER") {
    return (
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="font-heading text-[28px] font-bold text-[#132F3B]">
              Register a family
            </h1>
            <p className="text-[14px] text-[#52646B] mt-1">
              Scan the parent QR wristband first, then click Add member to connect all family members under the same Family ID.
            </p>
          </div>
          <div className="flex items-center gap-2">
            {activeStaffFamily && (
              <button
                type="button"
                onClick={resetStaffFamilyFlow}
                className="h-10 px-4 rounded-[10px] border border-[#D3DBD7] bg-white hover:bg-[#F7F8F4] text-[13px] font-semibold text-[#132F3B] inline-flex items-center gap-1.5"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                Register another family
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                setSearchParams({});
                setView("INVENTORY");
              }}
              className="h-10 px-4 rounded-[10px] border border-[#D3DBD7] bg-white text-[13px] font-semibold text-[#132F3B]"
            >
              Back to QR inventory
            </button>
          </div>
        </div>

        {errorMsg && (
          <div role="alert" className="bg-[#FCEBE7] text-[#A33327] text-sm rounded-[12px] p-3.5">
            {errorMsg}
          </div>
        )}
        {assistSuccess && (
          <div className="bg-[#D9EEE5] text-[#087F70] text-sm font-medium rounded-[12px] p-3.5 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>{assistSuccess}</span>
          </div>
        )}

        {!canRegisterStaff ? (
          <div className="bg-[#FFF1D9] text-[#5C4110] rounded-[12px] p-4 text-[14px]">
            Your role ({user?.role}) cannot perform staff-assisted registration. Sign in as Volunteer, Helpdesk, Reg Operator, Officer, or Admin.
          </div>
        ) : !activeStaffFamily ? (
          <div className="space-y-5">
            {/* Step 1: Scan Parent QR (identical flow to Parent /family page) */}
            <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-6 space-y-4">
              <div className="flex items-center gap-2">
                <span className="inline-flex items-center justify-center w-7 h-7 rounded-full bg-[#087F70] text-white text-[13px] font-bold">
                  1
                </span>
                <h2 className="font-heading text-[20px] font-bold text-[#132F3B]">
                  Scan parent / guardian QR wristband
                </h2>
              </div>
              <p className="text-[13px] text-[#52646B]">
                Use the camera, upload a QR photo from gallery, or type the wristband reference (for example, IND-001).
              </p>

              <QrScannerInput
                submitLabel={parentLookupBusy ? "Checking..." : "Verify parent QR"}
                placeholder="Scan QR or enter IND-001"
                onDetected={handleParentQrDetected}
              />

              {assistRef && (
                <div className="text-[13px] text-[#52646B]">
                  Scanned code: <span className="font-semibold text-[#132F3B]">{assistRef}</span>
                </div>
              )}
            </div>

            {/* Step 1B: Scanned QR is ALREADY assigned -> open existing family to add members */}
            {parentScanResult?.viewer_scope === "STAFF" && parentScanResult.member && (
              <div className="bg-white border-2 border-[#087F70]/40 rounded-[16px] p-6 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <span className="inline-block bg-[#D9EEE5] text-[#087F70] text-[11px] font-bold tracking-[0.06em] uppercase px-2.5 py-1 rounded-md">
                      ALREADY REGISTERED · {parentScanResult.printable_ref || assistRef}
                    </span>
                    <h3 className="font-heading text-[20px] font-bold text-[#132F3B] mt-2">
                      Family {parentScanResult.family_ref} — {parentScanResult.guardian_name || parentScanResult.member.full_name}
                    </h3>
                    <p className="text-[13px] text-[#52646B] mt-0.5">
                      Registered member: {parentScanResult.member.full_name}
                      {parentScanResult.guardian_phone ? ` · Mobile: ${parentScanResult.guardian_phone}` : ""}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      const m = parentScanResult.member!;
                      const gName = parentScanResult.guardian_name || m.full_name;
                      const gPhone = parentScanResult.guardian_phone || "";
                      setAssistGuardian(gName);
                      setAssistPhone(gPhone);
                      setActiveGuardianName(gName);
                      setActiveStaffFamily({
                        id: m.family_id,
                        event_id: eventId,
                        family_ref: parentScanResult.family_ref || "FAM",
                        primary_phone_e164: gPhone,
                        preferred_lang: m.preferred_lang || "en",
                        version: 1,
                        members: [m],
                        emergency_contacts: parentScanResult.emergency_contacts || [],
                        guardians: [],
                      });
                      setShowAddMemberPanel(true);
                      setAssistSuccess(null);
                    }}
                    className="h-11 px-5 rounded-[12px] bg-[#087F70] hover:bg-[#06695C] text-white text-[14px] font-semibold inline-flex items-center gap-2"
                  >
                    <UserPlus className="w-4 h-4" />
                    Open family &amp; add members
                  </button>
                </div>
              </div>
            )}

            {/* Step 1A: Scanned QR is UNASSIGNED -> Register parent first */}
            {parentScanResult?.viewer_scope === "UNASSIGNED" && (
              <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-6 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="inline-block bg-[#D9EEE5] text-[#087F70] text-[11px] font-bold tracking-[0.06em] uppercase px-2.5 py-1 rounded-md">
                      UNASSIGNED WRISTBAND · {parentScanResult.printable_ref || assistRef}
                    </span>
                    <h3 className="font-heading text-[20px] font-bold text-[#132F3B] mt-2">
                      Register Parent / Guardian Details
                    </h3>
                  </div>
                </div>

                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    setErrorMsg(null);
                    const parsed = parseRefOrToken(parentScanResult.printable_ref || assistRef);
                    assistMutation.mutate({
                      guardian_phone: assistPhone.trim(),
                      guardian_name: assistGuardian.trim(),
                      preferred_lang: assistLang,
                      printable_ref: parsed.printable_ref,
                      token: parsed.token,
                      consent_accepted: true,
                      member: {
                        full_name: assistGuardian.trim(),
                        approx_age: assistAge ? Number(assistAge) : undefined,
                        preferred_lang: assistLang,
                        relationship_to_guardian: "Self",
                        event_clothing: assistDetails.trim() || undefined,
                        photo_base64: assistPhotoBase64 || undefined,
                      },
                    });
                  }}
                  className="space-y-4"
                >
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div className="space-y-1.5">
                      <label className="block text-[13px] font-medium text-[#132F3B]">
                        Parent / Guardian full name *
                      </label>
                      <input
                        type="text"
                        required
                        value={assistGuardian}
                        onChange={(e) => setAssistGuardian(e.target.value)}
                        placeholder="Ramesh Kumar"
                        className={inputClass}
                      />
                    </div>
                    <div className="space-y-1.5">
                      <label className="block text-[13px] font-medium text-[#132F3B]">
                        Mobile number *
                      </label>
                      <input
                        type="tel"
                        required
                        value={assistPhone}
                        onChange={(e) => setAssistPhone(e.target.value)}
                        placeholder="+91 9XXXX XX482"
                        className={inputClass}
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <div className="space-y-1.5">
                      <label className="block text-[13px] font-medium text-[#132F3B]">Age</label>
                      <input
                        type="number"
                        value={assistAge}
                        onChange={(e) => setAssistAge(e.target.value)}
                        placeholder="38"
                        className={inputClass}
                      />
                    </div>
                    <div className="space-y-1.5">
                      <label className="block text-[13px] font-medium text-[#132F3B]">
                        Preferred language
                      </label>
                      <select
                        value={assistLang}
                        onChange={(e) => setAssistLang(e.target.value)}
                        className={inputClass}
                      >
                        <option value="en">English</option>
                        <option value="te">Telugu (తెలుగు)</option>
                        <option value="hi">Hindi (हिन्दी)</option>
                      </select>
                    </div>
                    <div className="space-y-1.5">
                      <label className="block text-[13px] font-medium text-[#132F3B]">
                        Clothing / identification
                      </label>
                      <input
                        type="text"
                        value={assistDetails}
                        onChange={(e) => setAssistDetails(e.target.value)}
                        placeholder="White kurta, glasses"
                        className={inputClass}
                      />
                    </div>
                  </div>

                  <div className="space-y-1.5">
                    <label className="block text-[13px] font-medium text-[#132F3B]">
                      Optional photo (saved with image embedding)
                    </label>
                    <input
                      type="file"
                      accept="image/*"
                      onChange={async (e) => {
                        const file = e.target.files?.[0];
                        if (!file) return;
                        try {
                          const { dataUrl } = await compressImageFileToBase64(file, 640);
                          setAssistPhotoBase64(dataUrl);
                          setAssistPhotoName(file.name);
                        } catch {
                          // ignore
                        }
                      }}
                      className="block w-full text-[13px] text-[#52646B] file:mr-3 file:py-2 file:px-3 file:rounded-lg file:border file:border-[#D3DBD7] file:bg-[#F7F8F4] file:text-[#132F3B] file:font-semibold"
                    />
                    {assistPhotoName && (
                      <div className="text-[12px] text-[#087F70] font-medium">
                        Photo ready: {assistPhotoName}
                      </div>
                    )}
                  </div>

                  <button
                    type="submit"
                    disabled={assistMutation.isPending}
                    className="w-full h-12 rounded-[12px] bg-[#087F70] hover:bg-[#06695C] disabled:opacity-60 text-white text-[15px] font-semibold"
                  >
                    {assistMutation.isPending ? "Registering parent..." : "Save parent & open family"}
                  </button>
                </form>
              </div>
            )}
          </div>
        ) : (
          <div className="space-y-5">
            {/* Step 2: Active Family Card with Add Member CTA (mirrors Guardian /family view) */}
            <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="inline-block bg-[#D9EEE5] text-[#087F70] text-[11px] font-bold tracking-[0.06em] uppercase px-2.5 py-1 rounded-md">
                      FAMILY ID · {activeStaffFamily.family_ref}
                    </span>
                    <span className="text-[12px] text-[#52646B] inline-flex items-center gap-1">
                      <Users className="w-3.5 h-3.5" />
                      {activeStaffFamily.members.length} registered
                    </span>
                  </div>
                  <h2 className="font-heading text-[22px] font-bold text-[#132F3B] mt-2">
                    {activeGuardianName || assistGuardian || "Registered Family"}
                  </h2>
                  {(activeStaffFamily.primary_phone_e164 || assistPhone) && (
                    <p className="text-[13px] text-[#52646B]">
                      Guardian Mobile: {activeStaffFamily.primary_phone_e164 || assistPhone}
                    </p>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => setShowAddMemberPanel((v) => !v)}
                  className="h-11 px-5 rounded-[12px] bg-[#087F70] hover:bg-[#06695C] text-white text-[14px] font-semibold inline-flex items-center gap-2"
                >
                  <UserPlus className="w-4 h-4" />
                  {showAddMemberPanel ? "Close add member" : "Add member"}
                </button>
              </div>

              <div className="divide-y divide-[#DDE3DF] border border-[#DDE3DF] rounded-[12px]">
                {activeStaffFamily.members.map((m) => (
                  <div
                    key={m.id}
                    className="px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-[14px]"
                  >
                    <div>
                      <div className="font-semibold text-[#132F3B]">
                        {m.full_name}
                        <span className="ml-2 text-[12px] font-normal text-[#52646B]">
                          ({m.relationship_to_guardian}
                          {m.approx_age ? ` · ${m.approx_age} yrs` : ""})
                        </span>
                      </div>
                      {m.event_clothing && (
                        <div className="text-[12px] text-[#52646B]">{m.event_clothing}</div>
                      )}
                    </div>
                    <span className="inline-flex items-center gap-1 bg-[#F7F8F4] border border-[#DDE3DF] px-2.5 py-1 rounded-md text-[12px] font-mono font-semibold text-[#132F3B]">
                      <QrCode className="w-3.5 h-3.5 text-[#087F70]" />
                      {m.active_tag_ref || "ASSIGNED"}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            {/* Add Member panel (opened via Add member button) */}
            {showAddMemberPanel && (
              <div className="bg-white border-2 border-[#087F70]/35 rounded-[16px] p-6 space-y-4">
                <div>
                  <h3 className="font-heading text-[19px] font-bold text-[#132F3B]">
                    Add family member to {activeStaffFamily.family_ref}
                  </h3>
                  <p className="text-[13px] text-[#52646B] mt-0.5">
                    Scan or enter a new QR wristband for this member so it links to Family {activeStaffFamily.family_ref}.
                  </p>
                </div>

                <div className="space-y-2">
                  <label className="block text-[13px] font-medium text-[#132F3B]">
                    1. Scan / upload member QR wristband *
                  </label>
                  <QrScannerInput
                    submitLabel="Use member QR"
                    placeholder="Scan QR or enter IND-002"
                    onDetected={(raw) => {
                      const clean = extractTagTokenOrRef(raw);
                      setMemberQrRaw(clean);
                      setErrorMsg(null);
                    }}
                  />
                  {memberQrRaw && (
                    <div className="text-[13px] font-medium text-[#087F70]">
                      Member QR ready: <span className="font-mono font-bold">{memberQrRaw}</span>
                    </div>
                  )}
                </div>

                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    setErrorMsg(null);
                    const phoneToUse = (activeStaffFamily.primary_phone_e164 || assistPhone).trim();
                    if (!phoneToUse) {
                      setErrorMsg("Enter guardian mobile number before adding a member.");
                      return;
                    }
                    if (!memberQrRaw.trim()) {
                      setErrorMsg("Scan or enter the family member's QR wristband first.");
                      return;
                    }
                    const parsed = parseRefOrToken(memberQrRaw);
                    assistMutation.mutate({
                      family_id: activeStaffFamily.id,
                      guardian_phone: phoneToUse,
                      guardian_name: activeGuardianName || assistGuardian || "Guardian",
                      preferred_lang: assistLang,
                      printable_ref: parsed.printable_ref,
                      token: parsed.token,
                      consent_accepted: true,
                      member: {
                        full_name: assistMember.trim(),
                        approx_age: assistAge ? Number(assistAge) : undefined,
                        preferred_lang: assistLang,
                        relationship_to_guardian: assistRel || "Child",
                        event_clothing: assistDetails.trim() || undefined,
                        photo_base64: assistPhotoBase64 || undefined,
                      },
                    });
                  }}
                  className="space-y-4 pt-2 border-t border-[#E6ECE9]"
                >
                  {!(activeStaffFamily.primary_phone_e164) && (
                    <div className="space-y-1.5">
                      <label className="block text-[13px] font-medium text-[#132F3B]">
                        Guardian mobile number *
                      </label>
                      <input
                        type="tel"
                        required
                        value={assistPhone}
                        onChange={(e) => setAssistPhone(e.target.value)}
                        placeholder="+91 9XXXX XX482"
                        className={inputClass}
                      />
                    </div>
                  )}

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <div className="sm:col-span-2 space-y-1.5">
                      <label className="block text-[13px] font-medium text-[#132F3B]">
                        Member full name *
                      </label>
                      <input
                        type="text"
                        required
                        value={assistMember}
                        onChange={(e) => setAssistMember(e.target.value)}
                        placeholder="Aarav Kumar"
                        className={inputClass}
                      />
                    </div>
                    <div className="space-y-1.5">
                      <label className="block text-[13px] font-medium text-[#132F3B]">Age</label>
                      <input
                        type="number"
                        value={assistAge}
                        onChange={(e) => setAssistAge(e.target.value)}
                        placeholder="8"
                        className={inputClass}
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <div className="space-y-1.5">
                      <label className="block text-[13px] font-medium text-[#132F3B]">
                        Relationship *
                      </label>
                      <select
                        value={assistRel}
                        onChange={(e) => setAssistRel(e.target.value)}
                        className={inputClass}
                      >
                        <option value="Child">Child</option>
                        <option value="Spouse">Spouse</option>
                        <option value="Elder">Elder</option>
                        <option value="Parent">Parent</option>
                        <option value="Sibling">Sibling</option>
                        <option value="Family member">Family member</option>
                      </select>
                    </div>
                    <div className="space-y-1.5">
                      <label className="block text-[13px] font-medium text-[#132F3B]">
                        Language
                      </label>
                      <select
                        value={assistLang}
                        onChange={(e) => setAssistLang(e.target.value)}
                        className={inputClass}
                      >
                        <option value="en">English</option>
                        <option value="te">Telugu (తెలుగు)</option>
                        <option value="hi">Hindi (हिन्दी)</option>
                      </select>
                    </div>
                    <div className="space-y-1.5">
                      <label className="block text-[13px] font-medium text-[#132F3B]">
                        Clothing / identification
                      </label>
                      <input
                        type="text"
                        value={assistDetails}
                        onChange={(e) => setAssistDetails(e.target.value)}
                        placeholder="Red shirt, blue cap"
                        className={inputClass}
                      />
                    </div>
                  </div>

                  <div className="space-y-1.5">
                    <label className="block text-[13px] font-medium text-[#132F3B]">
                      Optional face photo (saved with image embedding)
                    </label>
                    <input
                      type="file"
                      accept="image/*"
                      onChange={async (e) => {
                        const file = e.target.files?.[0];
                        if (!file) return;
                        try {
                          const { dataUrl } = await compressImageFileToBase64(file, 640);
                          setAssistPhotoBase64(dataUrl);
                          setAssistPhotoName(file.name);
                        } catch {
                          // ignore
                        }
                      }}
                      className="block w-full text-[13px] text-[#52646B] file:mr-3 file:py-2 file:px-3 file:rounded-lg file:border file:border-[#D3DBD7] file:bg-[#F7F8F4] file:text-[#132F3B] file:font-semibold"
                    />
                    {assistPhotoName && (
                      <div className="text-[12px] text-[#087F70] font-medium">
                        Photo ready: {assistPhotoName}
                      </div>
                    )}
                  </div>

                  <button
                    type="submit"
                    disabled={assistMutation.isPending}
                    className="w-full h-12 rounded-[12px] bg-[#087F70] hover:bg-[#06695C] disabled:opacity-60 text-white text-[15px] font-semibold"
                  >
                    {assistMutation.isPending ? "Adding member..." : `Assign band & add to ${activeStaffFamily.family_ref}`}
                  </button>
                </form>
              </div>
            )}
          </div>
        )}
      </div>
    );
  }

  // Screen 25 · QR inventory and lifecycle
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-heading text-[28px] leading-[1.2] font-bold text-[#132F3B]">
            Wristbands, ready before arrival
          </h1>
          <p className="text-[14px] text-[#52646B] mt-1">
            Pre-generated QR tokens are assigned to one member at registration.
          </p>
        </div>
        {canRegisterStaff && (
          <button
            type="button"
            onClick={() => setView("REGISTER")}
            className="h-10 px-4 rounded-[10px] border border-[#D3DBD7] bg-white hover:bg-[#F7F8F4] text-[13px] font-semibold text-[#132F3B]"
          >
            Register family at desk
          </button>
        )}
      </div>

      {errorMsg && (
        <div role="alert" className="bg-[#FCEBE7] text-[#A33327] text-sm rounded-[12px] p-3.5">
          {errorMsg}
        </div>
      )}
      {replaceSuccess && (
        <div className="bg-[#D9EEE5] text-[#087F70] text-sm font-medium rounded-[12px] p-3.5">
          {replaceSuccess}
        </div>
      )}

      {/* 3 Inventory KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-1.5">
          <div className="text-[13px] text-[#52646B]">Available</div>
          <div className="font-heading text-[32px] font-bold text-[#132F3B] tabular-nums">
            {(summary?.counts.UNASSIGNED ?? 0).toLocaleString()}
          </div>
          <div className="text-[12px] text-[#52646B]">Ready to assign</div>
        </div>

        <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-1.5">
          <div className="text-[13px] text-[#52646B]">Assigned</div>
          <div className="font-heading text-[32px] font-bold text-[#132F3B] tabular-nums">
            {(summary?.counts.ASSIGNED ?? 0).toLocaleString()}
          </div>
          <div className="text-[12px] text-[#52646B]">One active band per member</div>
        </div>

        <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-1.5">
          <div className="text-[13px] text-[#52646B]">Revoked / replaced</div>
          <div className="font-heading text-[32px] font-bold text-[#132F3B] tabular-nums">
            {((summary?.counts.REVOKED ?? 0) + (summary?.counts.LOST ?? 0)).toLocaleString()}
          </div>
          <div className="text-[12px] text-[#52646B]">No longer valid</div>
        </div>
      </div>

      {/* Main Inventory Card */}
      <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <h2 className="font-heading text-[22px] font-bold text-[#132F3B]">
              Batch {summary?.latest_batch?.batch_code || "IND"} · Print inventory
            </h2>
            <p className="text-[13px] text-[#52646B] mt-0.5">
              Image filenames help operators find bands. The QR payload uses an opaque random token.
            </p>
          </div>

          {user?.role === "SUPER_ADMIN" && (
            <button
              type="button"
              onClick={() => setShowBatchForm((v) => !v)}
              className="px-5 h-11 rounded-[12px] bg-[#087F70] hover:bg-[#06695C] text-white text-[14px] font-semibold shrink-0"
            >
              Generate print batch
            </button>
          )}
        </div>

        {showBatchForm && user?.role === "SUPER_ADMIN" && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              generateMutation.mutate({
                event_id: eventId,
                batch_code: batchCode,
                pack_count: packCount,
                pack_size: packSize,
                base_url: window.location.origin,
              });
            }}
            className="bg-[#F7F8F4] border border-[#DDE3DF] rounded-[12px] p-4 grid grid-cols-1 sm:grid-cols-4 gap-3"
          >
            <input
              type="text"
              required
              value={batchCode}
              onChange={(e) => setBatchCode(e.target.value)}
              placeholder="Batch code (e.g. GP027)"
              className={`${inputClass} uppercase`}
            />
            <input
              type="number"
              min={1}
              max={100}
              aria-label="Pack count"
              value={packCount}
              onChange={(e) => setPackCount(Number(e.target.value))}
              className={inputClass}
            />
            <input
              type="number"
              min={1}
              max={12}
              aria-label="Tags per pack"
              value={packSize}
              onChange={(e) => setPackSize(Number(e.target.value))}
              className={inputClass}
            />
            <button
              type="submit"
              disabled={generateMutation.isPending}
              className="h-11 rounded-[10px] bg-[#132F3B] text-white text-[13px] font-semibold"
            >
              {generateMutation.isPending ? "Generating..." : `Generate ${packCount * packSize} bands`}
            </button>
          </form>
        )}

        <ul className="space-y-2 text-[14px] text-[#4B5E65]">
          {summary?.tags.slice(0, 8).map((t) => (
            <li key={t.id} className="flex flex-wrap items-center gap-2">
              <span className="font-mono font-bold text-[#132F3B]">{t.printable_ref}</span>
              <span>·</span>
              <span
                className={
                  t.status === "ASSIGNED"
                    ? "text-[#087F70] font-medium"
                    : t.status === "REVOKED" || t.status === "LOST"
                      ? "text-[#A33327] font-medium"
                      : "text-[#52646B]"
                }
              >
                {t.status === "UNASSIGNED"
                  ? "Available"
                  : t.status === "ASSIGNED"
                    ? "Assigned"
                    : t.status}
              </span>
              <span>·</span>
              <span>
                {t.member_name
                  ? `${t.member_name} / ${t.family_ref}`
                  : "Ready for assignment"}
              </span>
            </li>
          ))}
        </ul>

        <button
          type="button"
          onClick={() => setView("REPLACE")}
          className="w-full sm:w-auto px-6 h-11 rounded-[12px] border border-[#D3DBD7] bg-white hover:bg-[#F7F8F4] text-[#132F3B] text-[14px] font-semibold"
        >
          Replace a lost or damaged band
        </button>

        {batchesQuery.data && batchesQuery.data.length > 0 && (
          <div className="text-[12px] text-[#52646B] pt-1">
            Batches: {batchesQuery.data.map((b) => `${b.batch_code} (${b.tag_count})`).join(" · ")}
          </div>
        )}
      </div>

      {/* Staff Lookup Utility */}
      <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 space-y-3">
        <h3 className="font-heading text-[18px] font-bold text-[#132F3B]">
          Staff wristband lookup
        </h3>
        <form onSubmit={handleLookup} className="flex gap-2">
          <input
            type="text"
            required
            value={lookupInput}
            onChange={(e) => setLookupInput(e.target.value)}
            placeholder="Printable ref (e.g. IND-001) or QR token"
            className={inputClass}
          />
          <button
            type="submit"
            className="px-5 h-11 rounded-[10px] bg-[#132F3B] text-white text-[13px] font-semibold shrink-0"
          >
            Lookup
          </button>
        </form>
        {lookupResult && (
          <div className="bg-[#F7F8F4] border border-[#DDE3DF] rounded-[12px] p-3.5 text-[13px] space-y-1">
            <div className="font-semibold text-[#132F3B]">
              Scope: {lookupResult.viewer_scope} · Status: {lookupResult.tag_status}
            </div>
            <p className="text-[#52646B]">{lookupResult.guidance_message}</p>
            {lookupResult.member && (
              <div>
                <strong>{lookupResult.member.full_name}</strong> · Family {lookupResult.family_ref}
              </div>
            )}
          </div>
        )}
      </div>

      <div className="bg-[#FFF1D9] text-[#5C4110] rounded-[12px] px-4 py-3 text-[13px]">
        Replacement revokes the old token and creates an audit event. Reprinting the same active token is a separate action.
      </div>
    </div>
  );
}
