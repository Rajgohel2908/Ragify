export interface AdminUser {
  id: number;
  email: string;
  display_name: string;
  is_platform_admin: boolean;
  email_verified?: boolean;
  mfa_enabled?: boolean;
}

let inMemoryCsrfToken: string | null = null;

function getCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

function getCsrfToken(): string | null {
  return inMemoryCsrfToken || getCookie("ragify_csrf") || getCookie("locus_csrf");
}

export async function adminFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers || {});
  const method = (init.method || "GET").toUpperCase();
  if (method !== "GET" && method !== "HEAD") {
    const csrf = getCsrfToken();
    if (csrf && !headers.has("X-Ragify-CSRF")) {
      headers.set("X-Ragify-CSRF", csrf);
    }
  }
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  return fetch(path, {
    ...init,
    headers,
    credentials: "include",
  });
}

export async function adminJson<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await adminFetch(path, init);
  if (res.status === 401 && typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
    window.location.href = "/login";
    throw new Error("Session expired");
  }
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      detail = data.detail || data.message || detail;
    } catch {}
    throw new Error(detail);
  }
  return res.json();
}

export async function fetchCurrentAdmin(): Promise<AdminUser | null> {
  try {
    const res = await adminFetch("/api/v1/auth/me");
    if (!res.ok) return null;
    const data = await res.json();
    if (data.csrf_token) inMemoryCsrfToken = data.csrf_token;
    const u = data.user || data;
    return {
      id: u.id,
      email: u.email,
      display_name: u.display_name || u.email,
      is_platform_admin: Boolean(u.is_platform_admin),
      email_verified: Boolean(u.email_verified),
      mfa_enabled: Boolean(u.mfa_enabled),
    };
  } catch {
    return null;
  }
}

export async function loginAdmin(email: string, password: string, totp_code?: string) {
  const res = await adminFetch("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password, totp_code: totp_code || undefined }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || "Invalid credentials");
  }
  if (data.csrf_token) inMemoryCsrfToken = data.csrf_token;
  return data;
}

export async function logoutAdmin() {
  await adminFetch("/api/v1/auth/logout", { method: "POST" }).catch(() => {});
  inMemoryCsrfToken = null;
  if (typeof window !== "undefined") {
    window.location.href = "/login";
  }
}
