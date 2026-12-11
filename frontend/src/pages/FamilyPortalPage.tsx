import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router-dom";
import {
  ApiClientError,
  requestGuardianOtp,
  verifyGuardianOtp,
} from "../api/client";
import {
  Eyebrow,
  MintNotice,
  MobileSubtitle,
  MobileTitle,
  SurfaceCard,
  mobileInputClass,
  primaryTealBtnClass,
  secondaryWhiteBtnClass,
} from "../components/MobileUI";
import { useAuth } from "../features/auth/AuthContext";
import { FamilyDashboardPage } from "./FamilyDashboardPage";

function maskPhone(raw: string): string {
  const digits = raw.replace(/\s+/g, "");
  if (digits.length < 4) return raw || "+91 9XXXX XX482";
  return `${digits.slice(0, Math.max(3, digits.length - 7))}XXXX XX${digits.slice(-3)}`;
}

export function FamilyPortalPage() {
  const { i18n } = useTranslation();
  const { user, applyAuthResponse } = useAuth();
  const [searchParams] = useSearchParams();
  const initialMode = searchParams.get("mode") === "register";

  const [phone, setPhone] = useState("");
  const [otpCode, setOtpCode] = useState("");
  const [step, setStep] = useState<"PHONE" | "OTP">("PHONE");
  const [countdown, setCountdown] = useState(30);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (step !== "OTP" || countdown <= 0) return;
    const timer = window.setInterval(() => {
      setCountdown((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [step, countdown]);

  if (user && user.role === "GUARDIAN") {
    return <FamilyDashboardPage startInAddMode={initialMode} />;
  }

  const sendOtp = async () => {
    setErrorMsg(null);
    setBusy(true);
    try {
      await requestGuardianOtp({
        phone,
        preferred_lang: i18n.language || "en",
      });
      setCountdown(30);
      setStep("OTP");
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Failed to send verification code");
    } finally {
      setBusy(false);
    }
  };

  const handleRequestOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    await sendOtp();
  };

  const handleVerifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setBusy(true);
    try {
      const resp = await verifyGuardianOtp({
        phone,
        code: otpCode,
        preferred_lang: i18n.language || "en",
      });
      applyAuthResponse(resp);
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Verification failed");
    } finally {
      setBusy(false);
    }
  };

  if (step === "OTP") {
    const formattedTimer = `00:${String(countdown).padStart(2, "0")}`;
    return (
      <div className="space-y-6">
        <div className="space-y-2.5">
          <Eyebrow>SECURE FAMILY ACCESS</Eyebrow>
          <MobileTitle>Check your messages</MobileTitle>
          <MobileSubtitle>
            Enter the 6-digit code sent to {maskPhone(phone)}.
          </MobileSubtitle>
        </div>

        {errorMsg && (
          <div role="alert" className="bg-[#FCEBE7] text-[#A33327] text-sm rounded-[12px] p-3.5">
            {errorMsg}
          </div>
        )}

        <form onSubmit={handleVerifyOtp} className="space-y-4">
          <div className="space-y-1.5">
            <label htmlFor="guardian-otp" className="block text-[14px] font-medium text-[#132F3B]">
              Verification code
            </label>
            <input
              id="guardian-otp"
              type="text"
              inputMode="numeric"
              required
              value={otpCode}
              onChange={(e) => setOtpCode(e.target.value)}
              placeholder="•  •  •  •  •  •"
              className={`${mobileInputClass} tracking-[0.28em] font-semibold`}
            />
          </div>

          <div className="space-y-3 pt-1">
            <button type="submit" disabled={busy} className={primaryTealBtnClass}>
              {busy ? "Verifying..." : "Verify & continue"}
            </button>
            <button
              type="button"
              onClick={() => {
                setOtpCode("");
                setStep("PHONE");
              }}
              className={secondaryWhiteBtnClass}
            >
              Change mobile number
            </button>
          </div>
        </form>

        <div className="text-[13px] text-[#52646B]">
          {countdown > 0 ? (
            <span>Resend code in {formattedTimer}</span>
          ) : (
            <button
              type="button"
              disabled={busy}
              onClick={sendOtp}
              className="text-[#087F70] font-semibold hover:underline"
            >
              Resend code now
            </button>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="space-y-2.5">
        <Eyebrow>FAMILY REGISTRATION</Eyebrow>
        <MobileTitle>
          Start with your
          <br />
          phone number.
        </MobileTitle>
        <MobileSubtitle>
          Keep your family connected throughout the gathering.
        </MobileSubtitle>
      </div>

      {errorMsg && (
        <div role="alert" className="bg-[#FCEBE7] text-[#A33327] text-sm rounded-[12px] p-3.5">
          {errorMsg}
        </div>
      )}

      <form onSubmit={handleRequestOtp} className="space-y-4">
        <div className="space-y-1.5">
          <label htmlFor="guardian-phone" className="block text-[14px] font-medium text-[#132F3B]">
            Mobile number
          </label>
          <input
            id="guardian-phone"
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

        <button type="submit" disabled={busy} className={primaryTealBtnClass}>
          {busy ? "Sending code..." : "Send verification code"}
        </button>
      </form>

      <SurfaceCard className="space-y-2">
        <h2 className="font-heading text-[20px] font-bold text-[#132F3B]">Before you begin</h2>
        <p className="text-[14px] leading-[1.52] text-[#4B5E65]">
          Have your family details ready. Photos are optional and require consent. A helpdesk can assist you.
        </p>
      </SurfaceCard>

      <p className="text-[12px] text-[#52646B]">
        Already registered? Use the same mobile number.
      </p>
    </div>
  );
}
