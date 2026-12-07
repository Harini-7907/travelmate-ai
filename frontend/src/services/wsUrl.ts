/**
 * TRAVELMATE AI — War Room WebSocket URL Builder
 *
 * Resolves the WebSocket endpoint URL cleanly across:
 * 1. Explicit VITE_WS_BASE_URL (e.g., wss://api.example.com or wss://api.example.com/api/v1/ws)
 * 2. Derived origin from absolute VITE_API_BASE_URL (https:// -> wss://, http:// -> ws://)
 * 3. Same-origin fallback using window.location (Vite dev proxy / Nginx reverse proxy)
 */

export interface WarRoomWsUrlOptions {
  wsBaseUrl?: string | null;
  apiBaseUrl?: string | null;
  location?: {
    protocol: string;
    host: string;
  } | null;
}

const WS_ROUTE_SUFFIX_RE = /(\/api\/v1\/ws|\/api\/v1|\/ws)\/?$/i;

function resolveAbsoluteWsOrigin(rawUrl?: string | null): string | null {
  if (!rawUrl) return null;
  const trimmed = rawUrl.trim();
  if (!trimmed) return null;

  // Relative URLs (such as "/api/v1" or "/api/v1/ws") defer to window.location
  if (trimmed.startsWith('/')) {
    return null;
  }

  let normalized = trimmed;
  if (/^https:\/\//i.test(normalized)) {
    normalized = `wss://${normalized.slice(8)}`;
  } else if (/^http:\/\//i.test(normalized)) {
    normalized = `ws://${normalized.slice(7)}`;
  } else if (!/^wss?:\/\//i.test(normalized)) {
    return null;
  }

  try {
    const parsed = new URL(normalized);
    if (parsed.protocol !== 'ws:' && parsed.protocol !== 'wss:') {
      return null;
    }
    // Strip trailing API/WS route suffixes to avoid double-appending /api/v1/ws
    const cleanPath = parsed.pathname
      .replace(/\/+$/, '')
      .replace(WS_ROUTE_SUFFIX_RE, '')
      .replace(/\/+$/, '');
    return `${parsed.protocol}//${parsed.host}${cleanPath}`;
  } catch {
    return null;
  }
}

function readViteEnv(key: 'VITE_WS_BASE_URL' | 'VITE_API_BASE_URL'): string | undefined {
  if (typeof import.meta === 'undefined') return undefined;
  const env = (import.meta as { env?: Record<string, string | undefined> }).env;
  return env?.[key];
}

export function buildWarRoomWebSocketUrl(
  tripId: string,
  ticket: string,
  options: WarRoomWsUrlOptions = {}
): string {
  const wsBase =
    options.wsBaseUrl !== undefined ? options.wsBaseUrl : readViteEnv('VITE_WS_BASE_URL');
  const apiBase =
    options.apiBaseUrl !== undefined ? options.apiBaseUrl : readViteEnv('VITE_API_BASE_URL');

  const resolvedOrigin =
    resolveAbsoluteWsOrigin(wsBase) ?? resolveAbsoluteWsOrigin(apiBase);

  const encodedTripId = encodeURIComponent(tripId);
  const encodedTicket = encodeURIComponent(ticket);

  if (resolvedOrigin) {
    return `${resolvedOrigin}/api/v1/ws/trips/${encodedTripId}?ticket=${encodedTicket}`;
  }

  const loc =
    options.location !== undefined
      ? options.location
      : typeof window !== 'undefined'
        ? window.location
        : null;
  const protocol = loc?.protocol === 'https:' ? 'wss:' : 'ws:';
  const host = loc?.host || 'localhost:5173';
  return `${protocol}//${host}/api/v1/ws/trips/${encodedTripId}?ticket=${encodedTicket}`;
}
