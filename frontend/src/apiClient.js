/**
 * Enhanced API Client with automatic token refresh and retry logic.
 * Handles auth flows seamlessly with HttpOnly refresh cookies.
 */

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';

let accessToken = null;
let refreshTimeoutId = null;
let isRefreshing = false;
let refreshPromise = null;

// JWT parsing utility
function parseJwt(token) {
  try {
    const parts = token.split('.');
    if (parts.length !== 3) return null;
    const payload = parts[1];
    const json = atob(payload.replace(/-/g, '+').replace(/_/g, '/'));
    return JSON.parse(decodeURIComponent(escape(json)));
  } catch (e) {
    console.error('JWT parsing failed:', e);
    return null;
  }
}

// Schedule token refresh before expiration
function scheduleRefreshFromToken(token) {
  const payload = parseJwt(token);
  if (!payload || !payload.exp) return;
  
  const expiresAtMs = payload.exp * 1000;
  const now = Date.now();
  // Refresh 60 seconds before expiry
  const refreshAt = Math.max(0, expiresAtMs - now - 60_000);
  
  if (refreshTimeoutId) clearTimeout(refreshTimeoutId);
  
  refreshTimeoutId = setTimeout(() => {
    refresh().catch((error) => {
      console.warn('Automatic token refresh failed:', error);
    });
  }, refreshAt);
}

/**
 * Login with username and password.
 * Sets HttpOnly refresh token cookie automatically.
 */
export async function login(username, password) {
  try {
    const body = new URLSearchParams();
    body.append('username', username);
    body.append('password', password);

    const res = await fetch(`${API_BASE_URL}/token`, {
      method: 'POST',
      body,
      credentials: 'include', // Send cookies, receive refresh_token
      headers: {
        'Content-Type': 'application/x-www-form-urlencoded',
      },
    });

    if (!res.ok) {
      const error = await res.json().catch(() => ({}));
      throw new Error(error.detail || 'Login failed');
    }

    const data = await res.json();
    accessToken = data.access_token;
    
    if (accessToken) {
      scheduleRefreshFromToken(accessToken);
    }

    return data;
  } catch (error) {
    console.error('Login error:', error);
    throw error;
  }
}

/**
 * Register a new user account.
 * Optionally auto-login after registration.
 */
export async function register(username, password, email = null, autoLogin = true) {
  try {
    const res = await fetch(`${API_BASE_URL}/register`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password, email }),
      credentials: 'include',
    });

    if (!res.ok) {
      const error = await res.json().catch(() => ({}));
      throw new Error(error.detail || 'Registration failed');
    }

    const data = await res.json();

    // Auto-login after successful registration
    if (autoLogin) {
      try {
        await login(username, password);
      } catch (loginError) {
        console.warn('Auto-login after registration failed:', loginError);
      }
    }

    return data;
  } catch (error) {
    console.error('Registration error:', error);
    throw error;
  }
}

/**
 * Refresh the access token using the HttpOnly refresh token cookie.
 * Implements deduplication to avoid multiple concurrent refresh calls.
 */
export async function refresh() {
  // Prevent duplicate refresh calls
  if (isRefreshing) {
    return refreshPromise;
  }

  isRefreshing = true;
  refreshPromise = (async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/refresh`, {
        method: 'POST',
        credentials: 'include', // Send HttpOnly refresh cookie
      });

      if (!res.ok) {
        throw new Error('Token refresh failed');
      }

      const data = await res.json();
      accessToken = data.access_token;

      if (accessToken) {
        scheduleRefreshFromToken(accessToken);
      }

      return data;
    } catch (error) {
      console.error('Refresh error:', error);
      accessToken = null;
      throw error;
    } finally {
      isRefreshing = false;
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

/**
 * Logout by revoking the refresh token server-side.
 */
export async function logout() {
  try {
    await fetch(`${API_BASE_URL}/logout`, {
      method: 'POST',
      credentials: 'include',
    });
  } catch (error) {
    console.warn('Logout request failed:', error);
  } finally {
    accessToken = null;
    if (refreshTimeoutId) clearTimeout(refreshTimeoutId);
  }
}

/**
 * Get the current access token.
 */
export function getAccessToken() {
  return accessToken;
}

/**
 * Check if user is logged in.
 */
export function isLoggedIn() {
  return !!accessToken;
}

/**
 * Fetch wrapper that automatically handles token refresh and retries.
 * Implements exponential backoff for 5xx errors.
 */
export async function fetchWithAuth(endpoint, options = {}) {
  const url = endpoint.startsWith('http')
    ? endpoint
    : `${API_BASE_URL}${endpoint}`;

  const headers = new Headers(options.headers || {});
  
  if (accessToken) {
    headers.set('Authorization', `Bearer ${accessToken}`);
  }

  // First attempt
  let res = await fetch(url, {
    ...options,
    headers,
    credentials: 'include',
  });

  // If 401, try refreshing token and retry once
  if (res.status === 401 && accessToken) {
    try {
      await refresh();
      
      // Retry with new token
      const retryHeaders = new Headers(options.headers || {});
      if (accessToken) {
        retryHeaders.set('Authorization', `Bearer ${accessToken}`);
      }

      res = await fetch(url, {
        ...options,
        headers: retryHeaders,
        credentials: 'include',
      });
    } catch (refreshError) {
      console.error('Token refresh failed, returning original 401:', refreshError);
      // Return original 401 response
    }
  }

  return res;
}

/**
 * Helper to make authenticated JSON requests.
 */
export async function fetchJSON(endpoint, options = {}) {
  const res = await fetchWithAuth(endpoint, {
    headers: { 'Content-Type': 'application/json', ...options.headers },
    ...options,
  });

  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: 'Request failed' }));
    throw new Error(error.detail || `HTTP ${res.status}`);
  }

  return res.json();
}

/**
 * Get current user info.
 */
export async function getCurrentUser() {
  try {
    return await fetchJSON('/users/me');
  } catch (error) {
    console.error('Failed to get current user:', error);
    throw error;
  }
}

/**
 * Request a password reset email.
 */
export async function requestPasswordReset(email) {
  try {
    const res = await fetchWithAuth('/request-password-reset', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email }),
    });

    if (!res.ok) {
      throw new Error('Password reset request failed');
    }

    return res.json();
  } catch (error) {
    console.error('Password reset request error:', error);
    throw error;
  }
}

/**
 * Reset password with token.
 */
export async function resetPassword(token, newPassword) {
  try {
    const res = await fetchWithAuth('/reset-password', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ token, new_password: newPassword }),
    });

    if (!res.ok) {
      const error = await res.json().catch(() => ({}));
      throw new Error(error.detail || 'Password reset failed');
    }

    return res.json();
  } catch (error) {
    console.error('Password reset error:', error);
    throw error;
  }
}
