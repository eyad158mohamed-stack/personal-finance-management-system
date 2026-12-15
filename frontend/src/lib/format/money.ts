/**
 * Money display and input. Amounts stay decimal strings end to end: Intl.NumberFormat
 * formats the string directly (no float rounding), and arithmetic is left to the backend.
 */
import type { Money } from "@/lib/api/types";

/** Backend input rule (app/core/money.py): up to 12 digits, at most 2 decimals. */
export const MONEY_PATTERN = /^-?[0-9]{1,12}(\.[0-9]{1,2})?$/;
export const POSITIVE_MONEY_PATTERN = /^[0-9]{1,12}(\.[0-9]{1,2})?$/;

const formatters = new Map<string, Intl.NumberFormat>();

function formatter(
  currency: string,
  signDisplay: "auto" | "exceptZero" | "never",
): Intl.NumberFormat {
  const key = `${currency}|${signDisplay}`;
  let f = formatters.get(key);
  if (!f) {
    try {
      f = new Intl.NumberFormat("en-US", {
        style: "currency",
        currency,
        currencyDisplay: "code",
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
        signDisplay,
      });
    } catch {
      f = new Intl.NumberFormat("en-US", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
        signDisplay,
      });
    }
    formatters.set(key, f);
  }
  return f;
}

/** "1234.50" + "EGP" -> "EGP 1,234.50". Uses the exact decimal string. */
export function formatMoney(
  amount: Money,
  currency: string,
  opts: { sign?: "auto" | "always" | "never" } = {},
): string {
  const sign = opts.sign === "always" ? "exceptZero" : (opts.sign ?? "auto");
  // Intl accepts numeric strings exactly (ES2023); the cast only satisfies older lib types.
  return formatter(currency, sign)
    .format(amount as unknown as number)
    .replace(/\u00a0/g, " ");
}

export function isNegative(amount: Money): boolean {
  return amount.trim().startsWith("-") && !/^-0*(\.0*)?$/.test(amount.trim());
}

export function isZero(amount: Money): boolean {
  return /^-?0*(\.0*)?$/.test(amount.trim());
}

/** Chart values only: charts need numbers. Never used for sums shown as figures. */
export function toChartNumber(amount: Money): number {
  const n = Number(amount);
  return Number.isFinite(n) ? n : 0;
}

/** Normalises user input ("1,234.5" -> "1234.5"); returns null when it is not valid money. */
export function normalizeMoneyInput(value: string, { allowNegative = false } = {}): string | null {
  const cleaned = value.replace(/[,\s]/g, "");
  const pattern = allowNegative ? MONEY_PATTERN : POSITIVE_MONEY_PATTERN;
  return pattern.test(cleaned) ? cleaned : null;
}
