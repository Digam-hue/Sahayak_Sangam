import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Link, useNavigate } from "react-router-dom";
import { ApiClientError, loginStaff } from "../api/client";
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

const staffLoginSchema = z.object({
  email: z.string().email("Enter a valid staff email"),
  password: z.string().min(6, "Password must be at least 6 characters"),
});

type StaffLoginValues = z.infer<typeof staffLoginSchema>;

type StaffPortalKey = "HELPDESK" | "VOLUNTEER" | "OFFICER" | "ADMIN";

const PORTAL_META: Record<
  StaffPortalKey,
  {
    label: string;
    scope: string;
    demoEmail: string;
    placeholder: string;
  }
> = {
  HELPDESK: {
    label: "Helpdesk",
    scope: "Desk registration, found-person intake, and wristband replacement.",
    demoEmail: "mgr1@sangam.org",
    placeholder: "mgr1@sangam.org or op1@sangam.org",
  },
  VOLUNTEER: {
    label: "Volunteer",
    scope: "Field found-person intake, public tip triage, and offline sync.",
    demoEmail: "vol1@sangam.org",
    placeholder: "vol1@sangam.org",
  },
  OFFICER: {
    label: "Officer",
    scope: "Match review, identity verification, handover approval, and audit trail.",
    demoEmail: "officer1@sangam.org",
    placeholder: "officer1@sangam.org",
  },
  ADMIN: {
    label: "Admin",
    scope: "QR batch printing, helpdesk setup, staff accounts, and event analytics.",
    demoEmail: "admin@sangam.org",
    placeholder: "admin@sangam.org",
  },
};

export function StaffLoginPage() {
  const { applyAuthResponse } = useAuth();
  const navigate = useNavigate();
  const [selectedPortal, setSelectedPortal] = useState<StaffPortalKey>("HELPDESK");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<StaffLoginValues>({
    resolver: zodResolver(staffLoginSchema),
  });

  const portal = PORTAL_META[selectedPortal];

  const onSubmit = async (values: StaffLoginValues) => {
    setErrorMsg(null);
    try {
      const resp = await loginStaff(values);
      applyAuthResponse(resp);
      navigate("/staff");
    } catch (err) {
      if (err instanceof ApiClientError) {
        setErrorMsg(err.message);
      } else {
        setErrorMsg("Sign in failed. Please try again.");
      }
    }
  };

  const handlePortalSwitch = (key: StaffPortalKey) => {
    setSelectedPortal(key);
    setErrorMsg(null);
  };

  const fillDemoAccount = () => {
    setValue("email", portal.demoEmail, { shouldValidate: true });
    setValue("password", "DemoStaff2026!", { shouldValidate: true });
    setErrorMsg(null);
  };

  return (
    <div className="space-y-6">
      <div className="space-y-2">
        <Eyebrow>AUTHORISED ACCESS</Eyebrow>
        <MobileTitle>Staff &amp; Officer Login</MobileTitle>
        <MobileSubtitle>
          Select your desk role and sign in with your official Sangam Sahayak credentials.
        </MobileSubtitle>
      </div>

      {/* Role portal selector */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2" role="tablist" aria-label="Staff role portal">
        {(Object.keys(PORTAL_META) as StaffPortalKey[]).map((key) => {
          const active = selectedPortal === key;
          return (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => handlePortalSwitch(key)}
              className={`h-10 px-3 rounded-[10px] text-[13px] font-semibold border transition ${
                active
                  ? "bg-[#132F3B] text-white border-[#132F3B]"
                  : "bg-white text-[#132F3B] border-[#D3DBD7] hover:bg-[#F1F5F2]"
              }`}
            >
              {PORTAL_META[key].label}
            </button>
          );
        })}
      </div>

      <MintNotice>{portal.scope}</MintNotice>

      {errorMsg && (
        <div role="alert" className="bg-[#FCEBE7] text-[#A33327] text-sm rounded-[12px] p-3.5">
          {errorMsg}
        </div>
      )}

      <SurfaceCard>
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
          <div className="space-y-1.5">
            <label htmlFor="staff-email" className="block text-[14px] font-medium text-[#132F3B]">
              Official Email
            </label>
            <input
              id="staff-email"
              type="email"
              autoComplete="email"
              {...register("email")}
              className={mobileInputClass}
              placeholder={portal.placeholder}
            />
            {errors.email && (
              <p className="text-xs text-[#A33327]">{errors.email.message}</p>
            )}
          </div>

          <div className="space-y-1.5">
            <label htmlFor="staff-password" className="block text-[14px] font-medium text-[#132F3B]">
              Password
            </label>
            <input
              id="staff-password"
              type="password"
              autoComplete="current-password"
              {...register("password")}
              className={mobileInputClass}
            />
            {errors.password && (
              <p className="text-xs text-[#A33327]">{errors.password.message}</p>
            )}
          </div>

          <div className="space-y-2.5 pt-1">
            <button
              type="submit"
              disabled={isSubmitting}
              className={primaryTealBtnClass}
            >
              {isSubmitting ? "Signing in..." : "Sign In"}
            </button>
            <button
              type="button"
              onClick={fillDemoAccount}
              className={secondaryWhiteBtnClass}
            >
              Use demo {portal.label.toLowerCase()} account
            </button>
          </div>
        </form>
      </SurfaceCard>

      <div className="flex items-center justify-between text-[12px] text-[#52646B]">
        <span>All staff access and case actions are audit-logged.</span>
        <Link to="/" className="text-[#087F70] font-semibold hover:underline shrink-0 ml-2">
          Back home
        </Link>
      </div>
    </div>
  );
}
