const _rawApi = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api").trim();
const _hostFixed =
  !_rawApi.startsWith("http") && !_rawApi.includes(".") && !_rawApi.startsWith("localhost")
    ? `${_rawApi}.onrender.com`
    : _rawApi;
const _withProto = _hostFixed.startsWith("http") ? _hostFixed : `https://${_hostFixed}`;
const API_BASE = _withProto.endsWith("/api") ? _withProto : `${_withProto.replace(/\/$/, "")}/api`;

export function getAuthToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("na_ai_token");
}

export function setAuthSession(token: string, user: unknown) {
  localStorage.setItem("na_ai_token", token);
  localStorage.setItem("na_ai_user", JSON.stringify(user));
}

export function clearAuthSession() {
  localStorage.removeItem("na_ai_token");
  localStorage.removeItem("na_ai_user");
}

export function getStoredUser() {
  if (typeof window === "undefined") return null;
  const raw = localStorage.getItem("na_ai_user");
  if (!raw) return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getAuthToken();
  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
    });
  } catch {
    throw new Error(
      "Could not reach the NA server. If running on Render free tier, the backend may be waking up (~30-50s)—please try again in a moment."
    );
  }

  if (!res.ok) {
    if (res.status === 401 && typeof window !== "undefined" && !path.startsWith("/auth/")) {
      clearAuthSession();
      window.location.href = "/login";
    }
    let detail = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      detail = err.detail || detail;
    } catch {
      // ignore json parse failure
    }
    throw new Error(detail);
  }
  return res.json();
}

export function getAudioStreamUrl(segmentId: number): string {
  return `${API_BASE}/student/audio/${segmentId}`;
}

export function getDiagramImageUrl(relativePath: string): string {
  return `${API_BASE}${relativePath}`;
}

