import { describe, expect, it } from "vitest";
import {
  addMonths,
  daysInMonth,
  formatDate,
  formatMonth,
  isValidIsoDate,
  monthRange,
  todayIn,
} from "./dates";

describe("todayIn", () => {
  it("uses the given time zone, not the browser's", () => {
    const instant = new Date("2026-12-31T23:30:00Z");
    expect(todayIn("UTC", instant)).toBe("2026-12-31");
    expect(todayIn("Africa/Cairo", instant)).toBe("2027-01-01");
    expect(todayIn("America/New_York", instant)).toBe("2026-12-31");
  });

  it("falls back to the local zone for an invalid zone", () => {
    expect(todayIn("Not/AZone", new Date("2026-06-15T12:00:00Z"))).toMatch(/^2026-06-1[45]$/);
  });
});

describe("month arithmetic", () => {
  it("crosses year boundaries", () => {
    expect(addMonths("2026-01", -1)).toBe("2025-12");
    expect(addMonths("2026-12", 1)).toBe("2027-01");
    expect(addMonths("2026-03", -14)).toBe("2025-01");
  });

  it("knows month lengths, leap years included", () => {
    expect(daysInMonth("2024-02")).toBe(29);
    expect(daysInMonth("2026-02")).toBe(28);
    expect(monthRange("2026-04")).toEqual({ from: "2026-04-01", to: "2026-04-30" });
  });
});

describe("formatting and validation", () => {
  it("formats calendar dates without time-zone shifts", () => {
    expect(formatDate("2026-01-01")).toBe("1 Jan 2026");
    expect(formatMonth("2026-12")).toBe("December 2026");
    expect(formatMonth("2026-12", "short")).toBe("Dec 2026");
  });

  it("validates ISO dates", () => {
    expect(isValidIsoDate("2026-02-28")).toBe(true);
    expect(isValidIsoDate("2026-02-29")).toBe(false);
    expect(isValidIsoDate("2026-13-01")).toBe(false);
    expect(isValidIsoDate("15/12/2026")).toBe(false);
  });
});
