/**
 * Token storage (see docs/frontend/security.md).
 *
 * The backend issues a 15-minute access token and a 7-day refresh token that rotates on every
 * use; it has no cookie-based flow, so an HttpOnly cookie is not available.
 *
 * Both tokens live in sessionStorage: they survive a reload but not closing the tab, and are
 * not shared between tabs. Sharing them (localStorage) would let two tabs refresh the same
 * token, which the backend treats as token theft and answers by revoking the session family
 * (ADR-0021). Keeping the access token across reloads also means a reload does not spend a
 * refresh: a reload that interrupted an in-flight refresh would otherwise lose the rotated
 * token and end the session.
 */
import type { TokenPair } from "@/lib/api/types";

const KEY = "pfms.session";

interface Stored {
  access: string;
  expiresAt: number;
  refresh: string;
}

function storage(): Storage | null {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

function load(): Stored | null {
  try {
    const raw = storage()?.getItem(KEY);
    if (!raw) return null;
    const v = JSON.parse(raw) as Partial<Stored>;
    return typeof v.access === "string" &&
      typeof v.refresh === "string" &&
      typeof v.expiresAt === "number"
      ? (v as Stored)
      : null;
  } catch {
    return null;
  }
}

let current: Stored | null = load();
const listeners = new Set<() => void>();

export const tokens = {
  get access(): string | null {
    return current?.access ?? null;
  },
  /** True when the access token is missing or expires within 30 s. */
  get accessStale(): boolean {
    return !current || Date.now() > current.expiresAt - 30_000;
  },
  get refresh(): string | null {
    return current?.refresh ?? null;
  },
  set(pair: TokenPair): void {
    current = {
      access: pair.access_token,
      expiresAt: Date.now() + pair.expires_in * 1000,
      refresh: pair.refresh_token,
    };
    storage()?.setItem(KEY, JSON.stringify(current));
    listeners.forEach((l) => l());
  },
  clear(): void {
    current = null;
    storage()?.removeItem(KEY);
    listeners.forEach((l) => l());
  },
  subscribe(listener: () => void): () => void {
    listeners.add(listener);
    return () => listeners.delete(listener);
  },
};
