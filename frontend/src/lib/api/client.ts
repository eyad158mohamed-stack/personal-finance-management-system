/**
 * The one HTTP client. Every API call goes through `api()`: base URL, JSON, bearer token,
 * one shared refresh when the access token is stale or rejected, and RFC 9457 errors turned
 * into ApiError. Components never call fetch directly.
 */
import { env } from "@/lib/env";
import { tokens } from "@/lib/auth/tokens";
import { ApiError, networkError, problemToError } from "./errors";
import type { TokenPair } from "./types";

type Query = Record<string, string | number | boolean | null | undefined>;

export interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown;
  query?: Query;
  /** Send the bearer token and refresh on 401. Default true. */
  auth?: boolean;
  signal?: AbortSignal;
}

/** Called once when the session can no longer be refreshed (expired or revoked). */
let onSessionExpired: (() => void) | null = null;
export function setSessionExpiredHandler(handler: (() => void) | null): void {
  onSessionExpired = handler;
}

export function buildUrl(path: string, query?: Query): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
  }
  const qs = params.toString();
  return `${env.apiBaseUrl}${path}${qs ? `?${qs}` : ""}`;
}

async function send(path: string, opts: RequestOptions, bearer: string | null): Promise<Response> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  if (bearer) headers.Authorization = `Bearer ${bearer}`;
  try {
    return await fetch(buildUrl(path, opts.query), {
      method: opts.method ?? "GET",
      headers,
      body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
      signal: opts.signal,
      credentials: "omit",
      cache: "no-store",
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw networkError();
  }
}

async function parse<T>(response: Response): Promise<T> {
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  let body: unknown = null;
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = null;
    }
  }
  if (!response.ok) {
    throw problemToError(response.status, body, {
      requestId: response.headers.get("X-Request-ID"),
      retryAfter: response.headers.get("Retry-After"),
    });
  }
  return body as T;
}

let refreshing: Promise<boolean> | null = null;

/**
 * Exchanges the stored refresh token for a new pair. Concurrent callers share one request:
 * the backend rotates refresh tokens and treats a second use of the same one as theft.
 */
export function refreshSession(): Promise<boolean> {
  refreshing ??= (async () => {
    const refreshToken = tokens.refresh;
    if (!refreshToken) return false;
    try {
      const response = await send(
        "/api/v1/auth/refresh",
        { method: "POST", body: { refresh_token: refreshToken } },
        null,
      );
      const pair = await parse<TokenPair>(response);
      tokens.set(pair);
      return true;
    } catch (err) {
      // A network failure keeps the refresh token so a later attempt can still succeed.
      if (err instanceof ApiError && !err.isNetwork) tokens.clear();
      if (err instanceof ApiError && err.isNetwork) throw err;
      return false;
    }
  })().finally(() => {
    refreshing = null;
  });
  return refreshing;
}

function expire(): never {
  tokens.clear();
  onSessionExpired?.();
  throw new ApiError({
    status: 401,
    code: "session_expired",
    detail: "Your session has ended. Sign in again.",
  });
}

export async function api<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const auth = opts.auth ?? true;
  if (!auth) return parse<T>(await send(path, opts, null));

  if (tokens.accessStale && !(await refreshSession())) expire();
  let response = await send(path, opts, tokens.access);
  if (response.status === 401) {
    // The access token may have been rejected early (clock skew, key rotation): refresh once.
    if (!(await refreshSession())) expire();
    response = await send(path, opts, tokens.access);
    if (response.status === 401) expire();
  }
  return parse<T>(response);
}

/** Fetches every page of a list endpoint (page_size max 100). For small, bounded lists. */
export async function fetchAll<T>(path: string, query: Query = {}, maxPages = 20): Promise<T[]> {
  const items: T[] = [];
  for (let page = 1; page <= maxPages; page++) {
    const result = await api<{ items: T[]; total: number }>(path, {
      query: { ...query, page, page_size: 100 },
    });
    items.push(...result.items);
    if (items.length >= result.total || result.items.length === 0) break;
  }
  return items;
}
