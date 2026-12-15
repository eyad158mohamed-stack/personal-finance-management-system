/** Build-time configuration (Vite inlines VITE_* values). Nothing here is secret. */
const raw = import.meta.env;

function list(value: string | undefined, fallback: string[]): string[] {
  const items = (value ?? "")
    .split(",")
    .map((s) => s.trim().toUpperCase())
    .filter(Boolean);
  return items.length ? items : fallback;
}

export const env = {
  /** Empty means same origin (the dev/preview proxy). No trailing slash. */
  apiBaseUrl: (raw.VITE_API_BASE_URL ?? "").replace(/\/+$/, ""),
  currencies: list(raw.VITE_SUPPORTED_CURRENCIES, ["EGP", "USD", "EUR", "GBP", "SAR", "AED"]),
  resetEmailDisabled: raw.VITE_RESET_EMAIL_DISABLED === "true",
} as const;
