import { describe, expect, it } from "vitest";
import { formatMoney, isNegative, isZero, normalizeMoneyInput } from "./money";

describe("formatMoney", () => {
  it("formats the exact decimal string with the currency code", () => {
    expect(formatMoney("1234.50", "EGP")).toBe("EGP 1,234.50");
    expect(formatMoney("0.10", "USD")).toBe("USD 0.10");
  });

  it("keeps precision beyond what a float can hold", () => {
    expect(formatMoney("999999999999999999.99", "USD")).toBe("USD 999,999,999,999,999,999.99");
  });

  it("shows signs on request and never for zero", () => {
    expect(formatMoney("-20.00", "EUR")).toBe("-EUR 20.00");
    expect(formatMoney("20.00", "EUR", { sign: "always" })).toBe("+EUR 20.00");
    expect(formatMoney("0.00", "EUR", { sign: "always" })).toBe("EUR 0.00");
  });
});

describe("sign helpers", () => {
  it("detects negative and zero amounts from the string", () => {
    expect(isNegative("-0.01")).toBe(true);
    expect(isNegative("-0.00")).toBe(false);
    expect(isNegative("5.00")).toBe(false);
    expect(isZero("0.00")).toBe(true);
    expect(isZero("-0")).toBe(true);
    expect(isZero("0.01")).toBe(false);
  });
});

describe("normalizeMoneyInput", () => {
  it("accepts what the backend accepts", () => {
    expect(normalizeMoneyInput("12")).toBe("12");
    expect(normalizeMoneyInput("12.5")).toBe("12.5");
    expect(normalizeMoneyInput("1,234.56")).toBe("1234.56");
    expect(normalizeMoneyInput("999999999999.99")).toBe("999999999999.99");
  });

  it("rejects more than 2 decimals, 13+ digits, exponents and junk", () => {
    expect(normalizeMoneyInput("1.234")).toBeNull();
    expect(normalizeMoneyInput("1000000000000")).toBeNull();
    expect(normalizeMoneyInput("1e5")).toBeNull();
    expect(normalizeMoneyInput("abc")).toBeNull();
    expect(normalizeMoneyInput("")).toBeNull();
  });

  it("allows negatives only when asked (opening balances)", () => {
    expect(normalizeMoneyInput("-5")).toBeNull();
    expect(normalizeMoneyInput("-5", { allowNegative: true })).toBe("-5");
  });
});
