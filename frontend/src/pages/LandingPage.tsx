import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { fetchHealth } from "../api/client";
import godavariGhatSunsetImg from "../assets/godavari-ghat-sunset.jpg";
import godavariPushkaraluBannerImg from "../assets/godavari-pushkaralu-2027.jpg";
import godavariPushkaraluGhatsImg from "../assets/godavari-pushkaralu-ghats.jpg";
import {
  Eyebrow,
  MintPill,
  MobileSubtitle,
  MobileTitle,
  darkNavyBtnClass,
  primaryTealBtnClass,
  secondaryWhiteBtnClass,
} from "../components/MobileUI";

const HERO_CAROUSEL_SLIDES = [
  {
    src: godavariGhatSunsetImg,
    alt: "Godavari riverfront ghats and bridge at sunrise",
    objectPosition: "object-center",
  },
  {
    src: godavariPushkaraluBannerImg,
    alt: "Godavari Pushkaralu 2027 celebration along the riverfront",
    objectPosition: "object-top",
  },
  {
    src: godavariPushkaraluGhatsImg,
    alt: "Devotees gathered across the Godavari Pushkaralu ghats",
    objectPosition: "object-center",
  },
] as const;

export function LandingPage() {
  const { t, i18n } = useTranslation();
  const [activeSlide, setActiveSlide] = useState(0);
  const [isPaused, setIsPaused] = useState(false);

  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    retry: 1,
  });

  useEffect(() => {
    if (isPaused) return;
    const timer = window.setInterval(() => {
      setActiveSlide((prev) => (prev + 1) % HERO_CAROUSEL_SLIDES.length);
    }, 4000);
    return () => window.clearInterval(timer);
  }, [isPaused]);

  const prevSlide = () => {
    setActiveSlide((prev) => (prev - 1 + HERO_CAROUSEL_SLIDES.length) % HERO_CAROUSEL_SLIDES.length);
  };

  const nextSlide = () => {
    setActiveSlide((prev) => (prev + 1) % HERO_CAROUSEL_SLIDES.length);
  };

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

      <div
        className="relative rounded-[16px] overflow-hidden bg-[#FAF6EC] border border-[#EAE5D7] shadow-sm select-none"
        onMouseEnter={() => setIsPaused(true)}
        onMouseLeave={() => setIsPaused(false)}
        aria-roledescription="carousel"
        aria-label="Godavari Pushkaralu highlights"
      >
        <div
          className="flex transition-transform duration-500 ease-out"
          style={{ transform: `translateX(-${activeSlide * 100}%)` }}
        >
          {HERO_CAROUSEL_SLIDES.map((slide, idx) => (
            <img
              key={slide.alt}
              src={slide.src}
              alt={slide.alt}
              loading={idx === 0 ? "eager" : "lazy"}
              className={`w-full shrink-0 h-48 sm:h-52 object-cover ${slide.objectPosition}`}
            />
          ))}
        </div>

        <button
          type="button"
          onClick={prevSlide}
          aria-label="Previous slide"
          className="absolute left-2.5 top-1/2 -translate-y-1/2 w-8 h-8 rounded-full bg-black/40 hover:bg-black/60 text-white flex items-center justify-center backdrop-blur-sm transition"
        >
          <ChevronLeft className="w-4 h-4" />
        </button>

        <button
          type="button"
          onClick={nextSlide}
          aria-label="Next slide"
          className="absolute right-2.5 top-1/2 -translate-y-1/2 w-8 h-8 rounded-full bg-black/40 hover:bg-black/60 text-white flex items-center justify-center backdrop-blur-sm transition"
        >
          <ChevronRight className="w-4 h-4" />
        </button>

        <div className="absolute bottom-2.5 inset-x-0 flex items-center justify-center gap-1.5">
          {HERO_CAROUSEL_SLIDES.map((slide, idx) => (
            <button
              key={slide.alt}
              type="button"
              onClick={() => setActiveSlide(idx)}
              aria-label={`Go to slide ${idx + 1}`}
              aria-current={activeSlide === idx ? "true" : undefined}
              className={`h-2 rounded-full transition-all ${
                activeSlide === idx ? "w-5 bg-white shadow" : "w-2 bg-white/60 hover:bg-white/85"
              }`}
            />
          ))}
        </div>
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
