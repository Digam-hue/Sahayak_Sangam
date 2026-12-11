export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ?? "/api/v1";

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    details?: unknown;
    request_id?: string | null;
  };
}

export class ApiClientError extends Error {
  status: number;
  code: string;
  details?: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

let inMemoryAccessToken: string | null = null;

export function setAccessToken(token: string | null) {
  inMemoryAccessToken = token;
}

export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

function getCookieValue(name: string): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (inMemoryAccessToken && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${inMemoryAccessToken}`);
  }
  const method = (options.method ?? "GET").toUpperCase();
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const csrf = getCookieValue("sangam_csrf_token");
    if (csrf && !headers.has("X-CSRF-Token")) {
      headers.set("X-CSRF-Token", csrf);
    }
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...options,
    headers,
    credentials: "include",
  });

  if (!response.ok) {
    let code = "HTTP_ERROR";
    let message = response.statusText || "Request failed";
    let details: unknown = undefined;
    try {
      const body = (await response.json()) as Partial<ApiErrorBody>;
      if (body.error) {
        code = body.error.code;
        message = body.error.message;
        details = body.error.details;
      }
    } catch {
      // Fallback to HTTP status text
    }
    throw new ApiClientError(response.status, code, message, details);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export interface HealthResponse {
  status: string;
  app: string;
  environment: string;
  database: string;
  timestamp: string;
}

export type UserRole =
  | "PUBLIC"
  | "GUARDIAN"
  | "REG_OPERATOR"
  | "VOLUNTEER"
  | "HELPDESK_MANAGER"
  | "OFFICER"
  | "SUPER_ADMIN";

export interface AssignedHelpdeskSummary {
  helpdesk_id: string;
  code: string;
  name: string;
  zone: string;
  assigned_role: UserRole;
}

export interface UserMe {
  id: string;
  user_type: "STAFF" | "GUARDIAN";
  role: UserRole;
  full_name: string;
  email?: string | null;
  phone_e164?: string | null;
  preferred_lang: string;
  is_active: boolean;
  helpdesks: AssignedHelpdeskSummary[];
}

export interface AuthResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in_seconds: number;
  user: UserMe;
}

export interface OtpRequestResponse {
  phone_e164: string;
  expires_at: string;
  delivery_mode: string;
  demo_mode: boolean;
}

export interface PublicHelpdesk {
  id: string;
  code: string;
  name: string;
  zone: string;
  location_desc: string;
  public_contact?: string | null;
  operating_status: "OPEN" | "BUSY" | "CLOSED";
}

export function fetchHealth(): Promise<HealthResponse> {
  return apiRequest<HealthResponse>("/health");
}

export function fetchMe(): Promise<UserMe> {
  return apiRequest<UserMe>("/auth/me");
}

export function loginStaff(payload: {
  email: string;
  password: string;
}): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/auth/staff/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function requestGuardianOtp(payload: {
  phone: string;
  preferred_lang: string;
}): Promise<OtpRequestResponse> {
  return apiRequest<OtpRequestResponse>("/auth/guardian/otp/request", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function verifyGuardianOtp(payload: {
  phone: string;
  code: string;
  full_name?: string;
  preferred_lang: string;
}): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/auth/guardian/otp/verify", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function logoutSession(): Promise<{ status: string }> {
  return apiRequest<{ status: string }>("/auth/logout", {
    method: "POST",
  });
}

export function fetchPublicHelpdesks(params?: {
  zone?: string;
  status?: string;
}): Promise<PublicHelpdesk[]> {
  const sp = new URLSearchParams();
  if (params?.zone) sp.set("zone", params.zone);
  if (params?.status) sp.set("status", params.status);
  const qs = sp.toString();
  return apiRequest<PublicHelpdesk[]>(`/public/helpdesks${qs ? `?${qs}` : ""}`);
}
