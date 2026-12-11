import { useEffect, useRef } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

interface LiveOpenStreetMapProps {
  pilgrimLat: number;
  pilgrimLng: number;
  pilgrimLabel?: string;
  pilgrimZone?: string;
  guardianLat?: number | null;
  guardianLng?: number | null;
  routeCoordinates?: [number, number][] | null;
  heightClass?: string;
}

export function LiveOpenStreetMap({
  pilgrimLat,
  pilgrimLng,
  pilgrimLabel = "Pilgrim last scanned",
  pilgrimZone,
  guardianLat,
  guardianLng,
  routeCoordinates,
  heightClass = "h-56",
}: LiveOpenStreetMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: [pilgrimLat, pilgrimLng],
      zoom: 16,
      zoomControl: true,
      attributionControl: true,
    });

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap",
      maxZoom: 19,
    }).addTo(map);

    const group = L.layerGroup().addTo(map);
    mapRef.current = map;
    layerGroupRef.current = group;

    return () => {
      map.remove();
      mapRef.current = null;
      layerGroupRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    const group = layerGroupRef.current;
    if (!map || !group) return;

    group.clearLayers();
    const boundsPoints: [number, number][] = [[pilgrimLat, pilgrimLng]];

    const pilgrimIcon = L.divIcon({
      className: "sangam-osm-pin",
      html: `<div style="width:18px;height:18px;border-radius:9999px;background:#DC2626;border:3px solid #FFFFFF;box-shadow:0 2px 8px rgba(0,0,0,0.35);"></div>`,
      iconSize: [18, 18],
      iconAnchor: [9, 9],
    });

    const pilgrimPopup = `<strong>${pilgrimLabel}</strong>${
      pilgrimZone ? `<br/><span>${pilgrimZone}</span>` : ""
    }<br/><span style="font-size:11px;color:#475569">${pilgrimLat.toFixed(5)}, ${pilgrimLng.toFixed(5)}</span>`;

    L.marker([pilgrimLat, pilgrimLng], { icon: pilgrimIcon }).bindPopup(pilgrimPopup).addTo(group);
    L.circle([pilgrimLat, pilgrimLng], {
      radius: 35,
      color: "#DC2626",
      fillColor: "#FCA5A5",
      fillOpacity: 0.2,
      weight: 1.5,
    }).addTo(group);

    if (typeof guardianLat === "number" && typeof guardianLng === "number") {
      boundsPoints.push([guardianLat, guardianLng]);
      const guardianIcon = L.divIcon({
        className: "sangam-osm-pin",
        html: `<div style="width:16px;height:16px;border-radius:9999px;background:#0D9488;border:3px solid #FFFFFF;box-shadow:0 2px 8px rgba(0,0,0,0.35);"></div>`,
        iconSize: [16, 16],
        iconAnchor: [8, 8],
      });
      L.marker([guardianLat, guardianLng], { icon: guardianIcon })
        .bindPopup("<strong>Your current location</strong>")
        .addTo(group);

      const lineCoords: [number, number][] =
        routeCoordinates && routeCoordinates.length >= 2
          ? routeCoordinates
          : [
              [guardianLat, guardianLng],
              [pilgrimLat, pilgrimLng],
            ];
      lineCoords.forEach((pt) => boundsPoints.push(pt));

      L.polyline(lineCoords, {
        color: "#0F766E",
        weight: 4,
        opacity: 0.9,
        dashArray: routeCoordinates && routeCoordinates.length >= 2 ? undefined : "6 6",
      }).addTo(group);
    }

    if (boundsPoints.length > 1) {
      map.fitBounds(L.latLngBounds(boundsPoints), { padding: [32, 32], maxZoom: 17 });
    } else {
      map.setView([pilgrimLat, pilgrimLng], 16);
    }

    const timer = window.setTimeout(() => {
      map.invalidateSize();
    }, 120);
    return () => window.clearTimeout(timer);
  }, [pilgrimLat, pilgrimLng, pilgrimLabel, pilgrimZone, guardianLat, guardianLng, routeCoordinates]);

  return (
    <div
      ref={containerRef}
      className={`w-full ${heightClass} overflow-hidden rounded-2xl border border-[#DCE5E2] bg-[#EEF3F1]`}
      style={{ zIndex: 1 }}
    />
  );
}
