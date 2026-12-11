import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { fetchHealth } from "../api/client";
import welcomeIllustrationImg from "../assets/welcome-illustration.png";
import {
  Eyebrow,
  MintPill,
  MobileSubtitle,
  MobileTitle,
  darkNavyBtnClass,
  primaryTealBtnClass,
  secondaryWhiteBtnClass,
} from "../components/MobileUI";

export function LandingPage() {
  const { t, i18n } = useTranslation();
  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    retry: 1,
  });

  const setLang = (lang: string) => {
    i18n.changeLanguage(lang);
    localStorage.setItem("sangam_lang", lang);
  };

  return (
    <div className="space-y-5">
      <div className="space-y-3">
        <Eyebrow>{t("welcomeEyebrow")}</Eyebrow>
        <MintPill>{t("welcomePill")}</MintPill>
        <MobileTitle>
          {t("welcomeTitleLine1")}
          <br />
          {t("welcomeTitleLine2")}
        </MobileTitle>
        <MobileSubtitle>{t("welcomeSubtitle")}</MobileSubtitle>
      </div>

      <div className="rounded-[16px] overflow-hidden bg-[#FAF6EC] border border-[#EAE5D7]">
        <img
          src={welcomeIllustrationImg}
          alt="Guardian, child, and staffed Sangam helpdesk illustration"
          className="w-full h-48 object-cover"
        />
      </div>

      <div className="space-y-3 pt-1">
        <Link to="/family?mode=register" className={primaryTealBtnClass}>
          {t("registerMyFamily")}
        </Link>
        <Link to="/family" className={secondaryWhiteBtnClass}>
          {t("myFamilyAndReports")}
        </Link>
        <Link to="/found-someone" className={darkNavyBtnClass}>
          {t("iFoundSomeone")}
        </Link>
      </div>

      <div className="pt-2 space-y-2 text-[13px] text-[#52646B]">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setLang("te")}
            className={`hover:text-[#087F70] ${i18n.language === "te" ? "font-semibold text-[#087F70]" : ""}`}
          >
            తెలుగు
          </button>
          <span aria-hidden="true">·</span>
          <button
            type="button"
            onClick={() => setLang("hi")}
            className={`hover:text-[#087F70] ${i18n.language === "hi" ? "font-semibold text-[#087F70]" : ""}`}
          >
            हिन्दी
          </button>
          <span aria-hidden="true">·</span>
          <button
            type="button"
            onClick={() => setLang("en")}
            className={`hover:text-[#087F70] ${i18n.language === "en" ? "font-semibold text-[#087F70]" : ""}`}
          >
            English
          </button>
        </div>

        <p>
          {t("staffSignInLead")}{" "}
          <Link
            to="/staff/login"
            className="text-[#132F3B] font-medium hover:text-[#087F70] underline underline-offset-2"
          >
            {t("staffSignInLink")}
          </Link>
        </p>

        <span
          data-testid="system-health-badge"
          className="sr-only"
        >
          {healthQuery.isSuccess
            ? `${t("systemOnline")} (${healthQuery.data.database})`
            : healthQuery.isError
              ? t("systemOffline")
              : t("systemChecking")}
        </span>
      </div>
    </div>
  );
}
