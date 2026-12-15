import { describe, expect, it } from "vitest";
import { ApiError, errorMessage, networkError, problemToError } from "./errors";

describe("problemToError", () => {
  it("reads an RFC 9457 body with field errors", () => {
    const err = problemToError(
      422,
      {
        status: 422,
        code: "validation_error",
        detail: "The request contains invalid fields.",
        errors: [
          {
            location: "body",
            field: "amount",
            code: "money_format",
            message: "Use up to 2 decimals.",
          },
        ],
      },
      { requestId: "req-1" },
    );
    expect(err).toBeInstanceOf(ApiError);
    expect(err.code).toBe("validation_error");
    expect(err.fieldErrors).toEqual([
      { location: "body", field: "amount", code: "money_format", message: "Use up to 2 decimals." },
    ]);
    expect(err.requestId).toBe("req-1");
  });

  it("survives non-JSON and malformed bodies", () => {
    const err = problemToError(502, null);
    expect(err.code).toBe("http_502");
    expect(err.message).toMatch(/server/i);
    expect(problemToError(400, { errors: [1, { field: 2 }] }).fieldErrors).toEqual([
      { location: "body", field: "", code: "invalid", message: "Invalid value." },
    ]);
  });

  it("parses Retry-After", () => {
    expect(
      problemToError(429, { code: "rate_limited", detail: "x" }, { retryAfter: "120" }).retryAfter,
    ).toBe(120);
  });
});

describe("errorMessage", () => {
  it("explains rate limits in minutes", () => {
    const err = new ApiError({ status: 429, code: "rate_limited", detail: "x", retryAfter: 61 });
    expect(errorMessage(err)).toBe("Too many attempts. Try again in 2 minutes.");
  });

  it("prefers the first field message for validation errors", () => {
    const err = new ApiError({
      status: 422,
      code: "validation_error",
      detail: "generic",
      fieldErrors: [{ location: "body", field: "a", code: "c", message: "Specific" }],
    });
    expect(errorMessage(err)).toBe("Specific");
  });

  it("has a network message and a generic fallback", () => {
    expect(networkError().isNetwork).toBe(true);
    expect(errorMessage(new Error("boom"))).toBe("Something went wrong. Try again.");
  });
});
