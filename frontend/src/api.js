const TOKEN_KEY = "algodesk_token";
const REFRESH_KEY = "algodesk_refresh";

// In dev this is empty → relative "/api/..." hits the Vite proxy. In production
// (e.g. on Vercel) set VITE_API_BASE to the deployed backend's URL so the static
// frontend talks to it directly. Trailing slash is trimmed.
const API_BASE = (import.meta.env.VITE_API_BASE || "").replace(/\/$/, "");
export const apiUrl = (path) => `${API_BASE}${path}`;

export function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}
export function getRefreshToken() {
  return localStorage.getItem(REFRESH_KEY);
}
export function setTokens(access, refresh) {
  if (access) localStorage.setItem(TOKEN_KEY, access);
  else localStorage.removeItem(TOKEN_KEY);
  if (refresh !== undefined) {
    if (refresh) localStorage.setItem(REFRESH_KEY, refresh);
    else localStorage.removeItem(REFRESH_KEY);
  }
}
// Back-compat helper.
export function setToken(token) {
  setTokens(token, token === null ? null : undefined);
}

async function tryRefresh() {
  const refresh = getRefreshToken();
  if (!refresh) return false;
  try {
    const res = await fetch(apiUrl("/api/auth/refresh"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refresh }),
    });
    if (!res.ok) return false;
    const data = await res.json();
    setTokens(data.access_token, undefined);
    return true;
  } catch {
    return false;
  }
}

async function rawRequest(path, { method, headers, body }) {
  return fetch(apiUrl(path), {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });
}

export async function api(path, { method = "GET", body, _retried } = {}) {
  const headers = { "Content-Type": "application/json" };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;

  let res = await rawRequest(path, { method, headers, body });

  // Transparent access-token refresh on expiry (once).
  if (res.status === 401 && !_retried && getRefreshToken() && !path.includes("/auth/")) {
    const ok = await tryRefresh();
    if (ok) return api(path, { method, body, _retried: true });
  }

  if (res.status === 204) return null;

  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }

  if (!res.ok) {
    const detail =
      (data && (data.detail || data.message)) || `Request failed (${res.status})`;
    throw new Error(
      Array.isArray(detail) ? detail.map((d) => d.msg).join(", ") : detail
    );
  }
  return data;
}
