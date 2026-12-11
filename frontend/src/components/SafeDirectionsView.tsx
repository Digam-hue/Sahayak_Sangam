import { Link } from "react-router-dom";
import schematicDirectionsImg from "../assets/schematic-directions.png";
import {
  Eyebrow,
  MobileSubtitle,
  MobileTitle,
  SurfaceCard,
  primaryTealBtnClass,
  secondaryWhiteBtnClass,
} from "./MobileUI";

interface SafeDirectionsViewProps {
  deskName?: string;
  deskZone?: string;
  locationDesc?: string;
  caseRef?: string;
  backLabel?: string;
  onBack: () => void;
}

export function SafeDirectionsView({
  deskName = "Desk 04",
  deskZone = "Kotilingala Ghat",
  locationDesc = "Gate 3",
  caseRef,
  backLabel = "Back to case updates",
  onBack,
}: SafeDirectionsViewProps) {
  return (
    <div className="space-y-5">
      <div className="space-y-2">
        <Eyebrow>NAVIGATION</Eyebrow>
        <MobileTitle>Meet at {deskName}</MobileTitle>
        <MobileSubtitle>{deskZone} · Staffed help point</MobileSubtitle>
      </div>

      <div className="space-y-2">
        <div className="rounded-[16px] overflow-hidden border border-[#DDE3DF] bg-[#F7F8F4]">
          <img
            src={schematicDirectionsImg}
            alt={`Schematic walking path to ${deskName}`}
            className="w-full h-52 object-cover"
          />
        </div>
        <p className="text-[11px] font-semibold tracking-[0.04em] uppercase text-[#52646B]">
          SCHEMATIC PREVIEW · NOT LIVE DIRECTIONS
        </p>
      </div>

      <SurfaceCard className="space-y-2.5">
        <h2 className="font-heading text-[20px] font-bold text-[#132F3B]">
          About 6 minutes · 420 m
        </h2>
        <ol className="text-[14px] leading-[1.55] text-[#4B5E65] space-y-1 list-decimal list-inside">
          <li>Follow the marked path past {locationDesc}.</li>
          <li>Continue towards the staffed help point in {deskZone}.</li>
          <li>
            {caseRef
              ? `Ask staff for case ${caseRef}.`
              : "Ask on-site helpdesk staff for immediate assistance."}
          </li>
        </ol>
      </SurfaceCard>

      <div className="space-y-3 pt-1">
        <Link to="/helpdesks" className={primaryTealBtnClass}>
          Open walking directions
        </Link>
        <button type="button" onClick={onBack} className={secondaryWhiteBtnClass}>
          {backLabel}
        </button>
      </div>

      <p className="text-[12px] text-[#52646B]">
        Use signed routes and follow on-site staff instructions.
      </p>
    </div>
  );
}
