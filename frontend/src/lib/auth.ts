export interface AuthUser {
  id: number;
  email: string;
  display_name?: string | null;
  is_platform_admin?: boolean;
  email_verified?: boolean;
  mfa_enabled?: boolean;
  created_at?: string;
  chat_preferences?: {
    response_style?: string;
    auto_expand_citations?: boolean;
  };
}

export interface AuthTenant {
  id: number;
  name: string;
  slug: string;
  plan?: string;
  status?: string;
  limits?: Record<string, unknown>;
  support_access_active?: boolean;
}

export interface AuthSessionInfo {
  id: number | string;
  created_at: string;
  last_seen_at: string;
  expires_at: string;
}

export interface AuthMeResponse {
  user: AuthUser;
  tenant: AuthTenant | null;
  role: string;
  session?: AuthSessionInfo;
  csrf_token?: string | null;
}

let inMemoryCsrfToken: string | null = null;

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const prefix = `${name}=`;
  const parts = document.cookie.split("; ");
  for (const part of parts) {
    if (part.startsWith(prefix)) {
      return decodeURIComponent(part.slice(prefix.length));
    }
  }
  return null;
}

export function formatApiError(detail: unknown, fallback: string): string {
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((item) =>
        typeof item === "string"
          ? item
          : item && typeof item === "object" && "msg" in item
          ? String((item as { msg: unknown }).msg)
          : JSON.stringify(item)
      )
      .join("; ");
  }
  if (detail && typeof detail === "object" && "msg" in detail) {
    return String((detail as { msg: unknown }).msg);
  }
  return fallback;
}

export function setCsrfToken(token: string | null | undefined): void {
  inMemoryCsrfToken = token || null;
}

export function getCsrfToken(): string | null {
  return inMemoryCsrfToken || readCookie("ragify_csrf") || readCookie("locus_csrf");
}

// Always use same-origin /api/* paths so Next.js rewrites proxy to BACKEND_URL with first-party cookies.
export const API_BASE_URL = "";

export function resolveApiUrl(input: RequestInfo | URL): RequestInfo | URL {
  if (typeof input !== "string" || !API_BASE_URL) {
    return input;
  }
  if (input.startsWith("http://") || input.startsWith("https://")) {
    return input;
  }
  if (input.startsWith("/api/v1/auth")) {
    return `${API_BASE_URL}${input}`;
  }
  if (input.startsWith("/api/")) {
    return `${API_BASE_URL}${input.slice(4)}`;
  }
  return input.startsWith("/") ? `${API_BASE_URL}${input}` : input;
}

export async function authFetch(
  input: RequestInfo | URL,
  init: RequestInit = {}
): Promise<Response> {
  const method = (init.method || "GET").toUpperCase();
  const headers = new Headers(init.headers);

  if (
    typeof init.body === "string" &&
    !headers.has("Content-Type")
  ) {
    headers.set("Content-Type", "application/json");
  }

  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const csrf = getCsrfToken();
    if (csrf && !headers.has("X-Ragify-CSRF")) {
      headers.set("X-Ragify-CSRF", csrf);
    }
  }

  return fetch(resolveApiUrl(input), {
    ...init,
    headers,
    credentials: "include",
  });
}

export interface GetMeResult {
  user: AuthMeResponse | null;
  unauthorized: boolean;
  transientError: boolean;
}

export async function getMeWithStatus(): Promise<GetMeResult> {
  try {
    const res = await authFetch("/api/v1/auth/me", { method: "GET" });
    if (res.status === 401 || res.status === 403) {
      return { user: null, unauthorized: true, transientError: false };
    }
    if (!res.ok) {
      return { user: null, unauthorized: false, transientError: true };
    }
    const data: AuthMeResponse = await res.json();
    if (data.csrf_token) {
      setCsrfToken(data.csrf_token);
    }
    return { user: data, unauthorized: false, transientError: false };
  } catch {
    return { user: null, unauthorized: false, transientError: true };
  }
}

export async function getMe(): Promise<AuthMeResponse | null> {
  const res = await getMeWithStatus();
  return res.user;
}

export async function logout(): Promise<void> {
  try {
    await authFetch("/api/v1/auth/logout", { method: "POST" });
  } finally {
    setCsrfToken(null);
  }
}

export async function logoutAll(): Promise<void> {
  try {
    await authFetch("/api/v1/auth/logout", {
      method: "POST",
      body: JSON.stringify({ all_sessions: true }),
    });
  } finally {
    setCsrfToken(null);
  }
}
