import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { MapPin, Phone, Search } from "lucide-react";
import { fetchPublicHelpdesks, PublicHelpdesk } from "../api/client";
import {
  Eyebrow,
  MobileSubtitle,
  MobileTitle,
  SurfaceCard,
  mobileInputClass,
} from "../components/MobileUI";

const STATUS_STYLE: Record<PublicHelpdesk["operating_status"], string> = {
  OPEN: "bg-[#D9EEE5] text-[#087F70]",
  BUSY: "bg-[#FFF1D9] text-[#5C4110]",
  CLOSED: "bg-[#FCEBE7] text-[#A33327]",
};

export function HelpdeskDirectoryPage() {
  const [zoneFilter, setZoneFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  const query = useQuery({
    queryKey: ["public-helpdesks", zoneFilter, statusFilter],
    queryFn: () =>
      fetchPublicHelpdesks({
        zone: zoneFilter || undefined,
        status: statusFilter || undefined,
      }),
  });

  return (
    <div className="space-y-5">
      <div className="space-y-2">
        <Eyebrow>STAFFED HELP POINTS</Eyebrow>
        <MobileTitle>Designated helpdesks</MobileTitle>
        <MobileSubtitle>
          Proceed to the nearest staffed helpdesk if you have lost someone or found a separated person.
        </MobileSubtitle>
      </div>

      <SurfaceCard className="space-y-3">
        <label className="relative block">
          <Search
            className="w-4 h-4 text-[#52646B] absolute left-3.5 top-4"
            aria-hidden="true"
          />
          <input
            type="text"
            value={zoneFilter}
            onChange={(e) => setZoneFilter(e.target.value)}
            placeholder="Filter by zone (e.g. Ghat 12, Main Entrance)..."
            className={`${mobileInputClass} pl-10`}
          />
        </label>
        <select
          aria-label="Filter by operating status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className={mobileInputClass}
        >
          <option value="">All statuses</option>
          <option value="OPEN">Open</option>
          <option value="BUSY">Busy</option>
          <option value="CLOSED">Closed</option>
        </select>
      </SurfaceCard>

      {query.isLoading && (
        <SurfaceCard className="text-sm text-[#4B5E65]">
          Loading helpdesk directory...
        </SurfaceCard>
      )}

      {query.isError && (
        <SurfaceCard className="bg-[#FCEBE7] border-[#A33327]/20 text-sm text-[#A33327]">
          Unable to load helpdesk directory right now.
        </SurfaceCard>
      )}

      {query.isSuccess && query.data.length === 0 && (
        <SurfaceCard className="text-sm text-[#4B5E65]">
          No listed helpdesks match your current filter.
        </SurfaceCard>
      )}

      {query.isSuccess && query.data.length > 0 && (
        <div className="space-y-3.5">
          {query.data.map((desk) => (
            <SurfaceCard key={desk.id} className="space-y-2.5">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <span className="text-[11px] font-bold uppercase tracking-[0.05em] text-[#087F70]">
                    {desk.zone} · {desk.code}
                  </span>
                  <h2 className="font-heading text-[18px] font-bold text-[#132F3B] mt-0.5">
                    {desk.name}
                  </h2>
                </div>
                <span
                  className={`px-2.5 py-1 text-[11px] font-bold rounded-full ${STATUS_STYLE[desk.operating_status]}`}
                >
                  {desk.operating_status}
                </span>
              </div>

              <p className="text-[14px] text-[#4B5E65] flex items-start gap-2">
                <MapPin className="w-4 h-4 text-[#087F70] shrink-0 mt-0.5" aria-hidden="true" />
                <span>{desk.location_desc}</span>
              </p>

              {desk.public_contact && (
                <p className="text-[14px] text-[#132F3B] font-medium flex items-center gap-2">
                  <Phone className="w-4 h-4 text-[#087F70] shrink-0" aria-hidden="true" />
                  <span>{desk.public_contact}</span>
                </p>
              )}
            </SurfaceCard>
          ))}
        </div>
      )}
    </div>
  );
}
