// Simple client-side helper for automatic access-token refresh
// Assumes API endpoints:
// - POST /token (form urlencoded) -> returns { access_token }
//   and sets HttpOnly cookie `refresh_token` (credentials: 'include')
// - POST /refresh -> reads cookie, returns { access_token } and rotates cookie
// - POST /logout -> revokes refresh cookie

let accessToken = null;
let refreshTimeoutId = null;

function parseJwt(token) {
  try {
    const parts = token.split('.');
    if (parts.length !== 3) return null;
    const payload = parts[1];
    const json = atob(payload.replace(/-/g, '+').replace(/_/g, '/'));
    return JSON.parse(decodeURIComponent(escape(json)));
  } catch (e) {
    return null;
  }
}

function scheduleRefreshFromToken(token) {
  const payload = parseJwt(token);
  if (!payload || !payload.exp) return;
  const expiresAtMs = payload.exp * 1000;
  const now = Date.now();
  // refresh 60 seconds before expiry (or immediately if already expired)
  const refreshAt = Math.max(0, expiresAtMs - now - 60_000);
  if (refreshTimeoutId) clearTimeout(refreshTimeoutId);
  refreshTimeoutId = setTimeout(() => {
    refresh().catch(() => {
      console.warn('Automatic refresh failed');
    });
  }, refreshAt);
}

export async function login(username, password) {
  const body = new URLSearchParams();
  body.append('username', username);
  body.append('password', password);

  const res = await fetch('/token', {
    method: 'POST',
    body,
    credentials: 'include', // important: receive refresh_token cookie
  });
  if (!res.ok) throw new Error('Login failed');
  const data = await res.json();
  accessToken = data.access_token;
  if (accessToken) scheduleRefreshFromToken(accessToken);
  return data;
}

export async function refresh() {
  const res = await fetch('/refresh', {
    method: 'POST',
    credentials: 'include', // send HttpOnly refresh cookie
  });
  if (!res.ok) throw new Error('Refresh failed');
  const data = await res.json();
  accessToken = data.access_token;
  if (accessToken) scheduleRefreshFromToken(accessToken);
  return data;
}

export async function logout() {
  await fetch('/logout', { method: 'POST', credentials: 'include' });
  accessToken = null;
  if (refreshTimeoutId) clearTimeout(refreshTimeoutId);
}

// wrapper that automatically refreshes on 401 and retries once
export async function fetchWithAuth(input, init = {}) {
  const headers = new Headers(init.headers || {});
  if (accessToken) headers.set('Authorization', 'Bearer ' + accessToken);
  const res = await fetch(input, { ...init, headers, credentials: 'include' });
  if (res.status !== 401) return res;

  // try refreshing and retry once
  try {
    await refresh();
  } catch (e) {
    return res; // original 401
  }
  // retry
  const headers2 = new Headers(init.headers || {});
  if (accessToken) headers2.set('Authorization', 'Bearer ' + accessToken);
  return fetch(input, { ...init, headers: headers2, credentials: 'include' });
}

// Usage notes:
// - Include this script in your frontend bundle.
// - Keep `accessToken` in JS memory only (not localStorage) for security.
// - The HttpOnly `refresh_token` cookie will be sent automatically by the browser.
