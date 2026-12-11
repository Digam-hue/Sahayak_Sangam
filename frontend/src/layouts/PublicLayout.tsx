import { ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { useAuth } from "../features/auth/AuthContext";
import { StaffWorkspaceLayout } from "../components/StaffWorkspaceLayout";

interface PublicLayoutProps {
  children: ReactNode;
}

const LANG_ORDER = ["en", "te", "hi"] as const;

export function PublicLayout({ children }: PublicLayoutProps) {
  const { t, i18n } = useTranslation();
  const { user } = useAuth();
  const location = useLocation();
  const isStaffWorkspace =
    location.pathname.startsWith("/staff") &&
    !location.pathname.startsWith("/staff/login");

  const handleLanguageChange = (lang: string) => {
    i18n.changeLanguage(lang);
    localStorage.setItem("sangam_lang", lang);
  };

  const cycleLanguage = () => {
    const idx = LANG_ORDER.indexOf(i18n.language as (typeof LANG_ORDER)[number]);
    const next = LANG_ORDER[(idx + 1) % LANG_ORDER.length];
    handleLanguageChange(next);
  };

  if (isStaffWorkspace && user && user.role !== "GUARDIAN") {
    return <StaffWorkspaceLayout>{children}</StaffWorkspaceLayout>;
  }

  return (
    <div className="min-h-screen flex flex-col bg-[#F7F8F4] text-[#132F3B]">
      <header className="bg-white border-b border-[#EAEEEA] sticky top-0 z-20">
        <div className="max-w-[440px] mx-auto px-6 h-16 flex items-center justify-between gap-4">
          <Link
            to="/"
            className="font-heading font-bold text-[20px] tracking-[-0.02em] text-[#132F3B] hover:opacity-85 transition"
          >
            {t("appName")}
          </Link>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={cycleLanguage}
              className="text-[13px] font-semibold text-[#087F70] hover:text-[#06695C] px-2 py-1.5 rounded-lg transition"
              title="Switch language (English / Telugu / Hindi)"
            >
              {i18n.language === "te"
                ? "తెలుగు / EN"
                : i18n.language === "hi"
                  ? "हिन्दी / EN"
                  : "EN / తెలుగు"}
            </button>
            <select
              aria-label="Language"
              value={i18n.language}
              onChange={(e) => handleLanguageChange(e.target.value)}
              className="sr-only"
            >
              <option value="en">EN</option>
              <option value="te">తెలుగు</option>
              <option value="hi">हिन्दी</option>
            </select>
          </div>
        </div>
      </header>

      <main className="flex-1 w-full max-w-[440px] mx-auto px-6 pt-7 pb-10">
        {children}
      </main>
    </div>
  );
}
