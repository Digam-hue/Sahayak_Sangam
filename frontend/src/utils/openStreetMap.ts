export interface Coordinates {
  lat: number;
  lng: number;
}

export interface ReverseGeocodeResult {
  label: string;
  displayName: string;
}

export interface WalkingDirectionStep {
  instruction: string;
  distanceMeters: number;
  durationSeconds: number;
}

export interface WalkingDirectionsResult {
  distanceMeters: number;
  durationSeconds: number;
  coordinates: [number, number][];
  steps: WalkingDirectionStep[];
}

export function getBrowserCoordinates(timeoutMs = 8000): Promise<Coordinates> {
  return new Promise((resolve, reject) => {
    if (typeof navigator === "undefined" || !navigator.geolocation) {
      reject(new Error("Browser geolocation is not available."));
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (position) => {
        resolve({
          lat: Number(position.coords.latitude.toFixed(6)),
          lng: Number(position.coords.longitude.toFixed(6)),
        });
      },
      (err) => {
        reject(new Error(err.message || "Location permission was denied."));
      },
      {
        enableHighAccuracy: true,
        timeout: timeoutMs,
        maximumAge: 15000,
      },
    );
  });
}

export async function reverseGeocodeOSM(lat: number, lng: number): Promise<ReverseGeocodeResult | null> {
  try {
    const url = `https://nominatim.openstreetmap.org/reverse?format=jsonv2&lat=${encodeURIComponent(
      String(lat),
    )}&lon=${encodeURIComponent(String(lng))}&zoom=18&addressdetails=1`;
    const res = await fetch(url, {
      headers: {
        Accept: "application/json",
      },
    });
    if (!res.ok) return null;
    const data = (await res.json()) as {
      display_name?: string;
      name?: string;
      address?: Record<string, string>;
    };
    const addr = data.address ?? {};
    const primary =
      data.name ||
      addr.attraction ||
      addr.road ||
      addr.neighbourhood ||
      addr.suburb ||
      addr.city_district ||
      addr.town ||
      addr.city;
    const secondary = addr.suburb || addr.city_district || addr.city || addr.town || addr.state;
    const label = [primary, secondary && secondary !== primary ? secondary : null]
      .filter(Boolean)
      .join(", ");
    return {
      label: label || data.display_name || `${lat.toFixed(5)}, ${lng.toFixed(5)}`,
      displayName: data.display_name || label || `${lat.toFixed(5)}, ${lng.toFixed(5)}`,
    };
  } catch {
    return null;
  }
}

function formatOsrmStep(step: {
  name?: string;
  maneuver?: { type?: string; modifier?: string };
}): string {
  const mType = step.maneuver?.type ?? "continue";
  const modifier = step.maneuver?.modifier ? ` ${step.maneuver.modifier}` : "";
  const road = step.name?.trim() ? ` onto ${step.name.trim()}` : "";
  if (mType === "depart") return `Head${modifier}${road}`;
  if (mType === "arrive") return "Arrive at pilgrim's last scanned location";
  if (mType === "turn" || mType === "fork" || mType === "end of road") {
    return `Turn${modifier}${road}`;
  }
  return `${mType.charAt(0).toUpperCase()}${mType.slice(1)}${modifier}${road}`;
}

export async function fetchWalkingDirectionsOSM(
  fromLat: number,
  fromLng: number,
  toLat: number,
  toLng: number,
): Promise<WalkingDirectionsResult | null> {
  try {
    const url = `https://router.project-osrm.org/route/v1/foot/${fromLng},${fromLat};${toLng},${toLat}?overview=full&geometries=geojson&steps=true`;
    const res = await fetch(url, { headers: { Accept: "application/json" } });
    if (!res.ok) return null;
    const data = (await res.json()) as {
      code?: string;
      routes?: Array<{
        distance: number;
        duration: number;
        geometry?: { coordinates?: [number, number][] };
        legs?: Array<{
          steps?: Array<{
            distance: number;
            duration: number;
            name?: string;
            maneuver?: { type?: string; modifier?: string };
          }>;
        }>;
      }>;
    };
    const route = data.routes?.[0];
    if (!route) return null;
    const coordinates: [number, number][] = (route.geometry?.coordinates ?? []).map(([lng, lat]) => [
      lat,
      lng,
    ]);
    const steps: WalkingDirectionStep[] = (route.legs?.[0]?.steps ?? []).map((step) => ({
      instruction: formatOsrmStep(step),
      distanceMeters: Math.round(step.distance),
      durationSeconds: Math.round(step.duration),
    }));
    return {
      distanceMeters: Math.round(route.distance),
      durationSeconds: Math.round(route.duration),
      coordinates,
      steps,
    };
  } catch {
    return null;
  }
}

export function formatDistance(meters: number): string {
  if (meters < 1000) return `${meters} m`;
  return `${(meters / 1000).toFixed(2)} km`;
}

export function formatDuration(seconds: number): string {
  const mins = Math.max(1, Math.round(seconds / 60));
  if (mins < 60) return `${mins} min walk`;
  const hrs = Math.floor(mins / 60);
  const rem = mins % 60;
  return rem > 0 ? `${hrs}h ${rem}m walk` : `${hrs}h walk`;
}

// Godavari Pushkaralu / Rajahmundry Ghat central anchor for zone-level fallback
const DEFAULT_GHAT_BASE: Coordinates = { lat: 17.0005, lng: 81.7715 };

export async function resolveZoneCoordinates(zoneText?: string | null): Promise<Coordinates> {
  const cleaned = (zoneText || "").trim();
  if (!cleaned) return DEFAULT_GHAT_BASE;

  try {
    const query = /rajahmundry|godavari|pushkar/i.test(cleaned)
      ? cleaned
      : `${cleaned}, Rajahmundry, Andhra Pradesh`;
    const url = `https://nominatim.openstreetmap.org/search?format=jsonv2&limit=1&q=${encodeURIComponent(
      query,
    )}`;
    const res = await fetch(url, { headers: { Accept: "application/json" } });
    if (res.ok) {
      const results = (await res.json()) as Array<{ lat?: string; lon?: string }>;
      const first = results[0];
      if (first?.lat && first?.lon) {
        const lat = Number(first.lat);
        const lng = Number(first.lon);
        if (!Number.isNaN(lat) && !Number.isNaN(lng)) {
          return { lat: Number(lat.toFixed(6)), lng: Number(lng.toFixed(6)) };
        }
      }
    }
  } catch {
    // fallback below
  }

  const ghatMatch = cleaned.match(/ghat\s*(\d+)/i);
  if (ghatMatch) {
    const idx = Number(ghatMatch[1]) % 40;
    return {
      lat: Number((DEFAULT_GHAT_BASE.lat + idx * 0.00045).toFixed(6)),
      lng: Number((DEFAULT_GHAT_BASE.lng + (idx % 5) * 0.00035).toFixed(6)),
    };
  }
  return DEFAULT_GHAT_BASE;
}

export async function getAutoLocationWithFallback(fallbackZone?: string | null): Promise<{
  lat: number;
  lng: number;
  label: string;
  source: "gps" | "network" | "zone";
}> {
  // 1. Exact browser GPS + OpenStreetMap Nominatim reverse geocode
  try {
    const coords = await getBrowserCoordinates(7000);
    const osmPlace = await reverseGeocodeOSM(coords.lat, coords.lng);
    return {
      lat: coords.lat,
      lng: coords.lng,
      label: osmPlace?.label || `GPS: ${coords.lat.toFixed(5)}, ${coords.lng.toFixed(5)}`,
      source: "gps",
    };
  } catch {
    // 2. Network / IP geolocation fallback (works on non-HTTPS LAN URLs)
  }

  try {
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), 3000);
    const res = await fetch("https://get.geojs.io/v1/ip/geo.json", {
      signal: controller.signal,
    });
    window.clearTimeout(timer);
    if (res.ok) {
      const data = (await res.json()) as {
        latitude?: string;
        longitude?: string;
        city?: string;
        region?: string;
      };
      const lat = Number(data.latitude);
      const lng = Number(data.longitude);
      if (!Number.isNaN(lat) && !Number.isNaN(lng)) {
        const place = [data.city, data.region].filter(Boolean).join(", ");
        const osmPlace = await reverseGeocodeOSM(lat, lng);
        return {
          lat: Number(lat.toFixed(6)),
          lng: Number(lng.toFixed(6)),
          label: osmPlace?.label || place || `Area: ${lat.toFixed(4)}, ${lng.toFixed(4)}`,
          source: "network",
        };
      }
    }
  } catch {
    // 3. Fallback to nearest event zone coordinates
  }

  const zoneCoords = await resolveZoneCoordinates(fallbackZone);
  return {
    lat: zoneCoords.lat,
    lng: zoneCoords.lng,
    label: fallbackZone?.trim() || "Godavari Pushkaralu Ghat Zone (Auto-detected)",
    source: "zone",
  };
}
