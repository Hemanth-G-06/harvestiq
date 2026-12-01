const API_BASE = (import.meta as any).env?.VITE_API_URL || 'http://localhost:8000';
const NODE_SENSOR_BASE = (import.meta as any).env?.VITE_EXISTING_SENSOR_URL || 'http://localhost:5001';

const TOKEN_KEY = 'harvestiq_token';
const LANG_KEY = 'harvestiq_lang';
const CACHE_PREFIX = 'harvestiq_cache_';

let unauthorizedHandler: (() => void) | null = null;

export function setUnauthorizedHandler(fn: (() => void) | null) {
  unauthorizedHandler = fn;
}

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null) {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

export function getStoredLanguage(): string {
  return localStorage.getItem(LANG_KEY) || 'en';
}

export function setStoredLanguage(lang: string) {
  localStorage.setItem(LANG_KEY, lang);
}

export function clearAllClientSessionData() {
  localStorage.removeItem(TOKEN_KEY);
  const keysToRemove: string[] = [];
  for (let i = 0; i < localStorage.length; i++) {
    const k = localStorage.key(i);
    if (k && k.startsWith(CACHE_PREFIX)) keysToRemove.push(k);
  }
  keysToRemove.forEach((k) => localStorage.removeItem(k));
  sessionStorage.clear();
}

export function getCachedData<T>(key: string): T | null {
  try {
    const raw = localStorage.getItem(CACHE_PREFIX + key);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}

export function setCachedData(key: string, data: unknown) {
  try {
    localStorage.setItem(CACHE_PREFIX + key, JSON.stringify({ data, cachedAt: new Date().toISOString() }));
  } catch {
    // ignore storage quota
  }
}

export async function apiFetch<T = any>(
  path: string,
  options: RequestInit = {},
  cacheKey?: string
): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    ...(options.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
    ...((options.headers as Record<string, string>) || {})
  };
  if (token) headers['Authorization'] = `Bearer ${token}`;

  try {
    const res = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
      credentials: 'include',
      cache: 'no-store'
    });
    if (res.status === 401 && !path.startsWith('/auth/')) {
      clearAllClientSessionData();
      unauthorizedHandler?.();
    }
    if (!res.ok) {
      const errBody = await res.json().catch(() => ({}));
      const msg =
        typeof errBody.detail === 'string'
          ? errBody.detail
          : errBody.error || `Request failed (${res.status})`;
      throw new Error(msg);
    }
    const contentType = res.headers.get('content-type') || '';
    const data = contentType.includes('text/csv')
      ? ((await res.text()) as unknown as T)
      : ((await res.json()) as T);
    if (cacheKey && (!options.method || options.method === 'GET')) {
      setCachedData(cacheKey, data);
    }
    return data;
  } catch (err) {
    if (cacheKey && (!options.method || options.method === 'GET')) {
      const cached = getCachedData<{ data: T }>(cacheKey);
      if (cached) return cached.data;
    }
    throw err;
  }
}

export { API_BASE, NODE_SENSOR_BASE };
