import { ReactNode } from "react";

export function Eyebrow({ children }: { children: ReactNode }) {
  return (
    <p className="text-[11px] font-bold tracking-[0.06em] uppercase text-[#087F70]">
      {children}
    </p>
  );
}

export function MintPill({ children }: { children: ReactNode }) {
  return (
    <span className="inline-block bg-[#D9EEE5] text-[#087F70] text-[11px] font-bold tracking-[0.06em] uppercase px-3.5 py-2 rounded-lg">
      {children}
    </span>
  );
}

export function UrgentPill({ children }: { children: ReactNode }) {
  return (
    <span className="inline-block bg-[#FCEBE7] text-[#A33327] text-[11px] font-bold tracking-[0.06em] uppercase px-3.5 py-2 rounded-lg">
      {children}
    </span>
  );
}

export function MobileTitle({ children }: { children: ReactNode }) {
  return (
    <h1 className="font-heading text-[28px] leading-[1.18] tracking-[-0.02em] font-bold text-[#132F3B]">
      {children}
    </h1>
  );
}

export function MobileSubtitle({ children }: { children: ReactNode }) {
  return <p className="text-[15px] leading-[1.48] text-[#4B5E65]">{children}</p>;
}

export function SurfaceCard({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={`bg-white border border-[#DDE3DF] rounded-[16px] p-5 ${className}`}
    >
      {children}
    </div>
  );
}

export function MintNotice({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={`bg-[#D9EEE5] text-[#132F3B] rounded-[14px] p-4 text-[13px] leading-[1.48] ${className}`}
    >
      {children}
    </div>
  );
}

export function AttentionNotice({
  children,
  className = "",
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={`bg-[#FFF1D9] text-[#5C4110] rounded-[14px] p-4 text-[13px] leading-[1.48] ${className}`}
    >
      {children}
    </div>
  );
}

export const mobileInputClass =
  "w-full h-12 px-4 bg-white border border-[#D3DBD7] rounded-[12px] text-[15px] text-[#132F3B] placeholder:text-[#8E9E99]";

export const primaryTealBtnClass =
  "w-full min-h-[48px] px-5 bg-[#087F70] hover:bg-[#06695C] disabled:opacity-60 text-white font-semibold text-[15px] rounded-[12px] inline-flex items-center justify-center transition";

export const secondaryWhiteBtnClass =
  "w-full min-h-[48px] px-5 bg-white hover:bg-[#F1F5F2] disabled:opacity-60 border border-[#D3DBD7] text-[#132F3B] font-semibold text-[15px] rounded-[12px] inline-flex items-center justify-center transition";

export const darkNavyBtnClass =
  "w-full min-h-[48px] px-5 bg-[#132F3B] hover:bg-[#0D222B] disabled:opacity-60 text-white font-semibold text-[15px] rounded-[12px] inline-flex items-center justify-center transition";

export const urgentRedBtnClass =
  "w-full min-h-[48px] px-5 bg-[#A33327] hover:bg-[#8C2A20] disabled:opacity-60 text-white font-semibold text-[15px] rounded-[12px] inline-flex items-center justify-center transition";
