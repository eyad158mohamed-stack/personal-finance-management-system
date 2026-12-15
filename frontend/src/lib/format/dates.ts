/**
 * Dates. The backend's "today" is the date in the user's IANA time zone (D-07), so the
 * client uses the profile time zone, not the browser's, for defaults and limits.
 * Calendar dates (YYYY-MM-DD) are handled as strings and never pass through Date + UTC.
 */
import type { IsoDate, Month } from "@/lib/api/types";

export function todayIn(timeZone: string, now: Date = new Date()): IsoDate {
  try {
    return new Intl.DateTimeFormat("en-CA", {
      timeZone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).format(now);
  } catch {
    return new Intl.DateTimeFormat("en-CA", {
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).format(now);
  }
}

export function monthOf(date: IsoDate): Month {
  return date.slice(0, 7);
}

function parseMonth(month: Month): [number, number] {
  const [y, m] = month.split("-").map(Number);
  return [y ?? 1970, m ?? 1];
}

const pad = (n: number) => String(n).padStart(2, "0");

export function addMonths(month: Month, delta: number): Month {
  const [y, m] = parseMonth(month);
  const index = y * 12 + (m - 1) + delta;
  return `${Math.floor(index / 12)}-${pad((index % 12) + 1)}`;
}

export function daysInMonth(month: Month): number {
  const [y, m] = parseMonth(month);
  return new Date(Date.UTC(y, m, 0)).getUTCDate();
}

/** Inclusive first and last day of a month. */
export function monthRange(month: Month): { from: IsoDate; to: IsoDate } {
  return { from: `${month}-01`, to: `${month}-${pad(daysInMonth(month))}` };
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const MONTHS_LONG = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

export function formatMonth(month: Month, style: "short" | "long" = "long"): string {
  const [y, m] = parseMonth(month);
  return `${(style === "long" ? MONTHS_LONG : MONTHS)[m - 1] ?? ""} ${y}`;
}

export function formatMonthShort(month: Month): string {
  const [, m] = parseMonth(month);
  return MONTHS[m - 1] ?? month;
}

export function formatDate(date: IsoDate): string {
  const [y, m, d] = date.split("-").map(Number);
  if (!y || !m || !d) return date;
  return `${d} ${MONTHS[m - 1] ?? ""} ${y}`;
}

export function formatTimestamp(ts: string, timeZone?: string): string {
  const date = new Date(ts);
  if (Number.isNaN(date.getTime())) return ts;
  try {
    return new Intl.DateTimeFormat("en-GB", {
      dateStyle: "medium",
      timeStyle: "short",
      timeZone,
    }).format(date);
  } catch {
    return date.toLocaleString();
  }
}

export function isValidIsoDate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const [y, m, d] = value.split("-").map(Number);
  return !!y && !!m && !!d && m <= 12 && d >= 1 && d <= daysInMonth(`${y}-${pad(m)}`);
}
