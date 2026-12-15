import { describe, expect, it } from "vitest";
import { registerSchema, resetSchema } from "./schemas";

describe("auth schemas", () => {
  const valid = {
    full_name: "Dana",
    email: "dana@example.com",
    password: "x".repeat(15),
    default_currency: "EGP",
  };

  it("accepts a valid registration", () => {
    expect(registerSchema.safeParse(valid).success).toBe(true);
  });

  it("mirrors the backend password length policy (15..128)", () => {
    expect(registerSchema.safeParse({ ...valid, password: "x".repeat(14) }).success).toBe(false);
    expect(registerSchema.safeParse({ ...valid, password: "x".repeat(129) }).success).toBe(false);
  });

  it("rejects malformed emails and blank names", () => {
    expect(registerSchema.safeParse({ ...valid, email: "not-an-email" }).success).toBe(false);
    expect(registerSchema.safeParse({ ...valid, full_name: "   " }).success).toBe(false);
  });

  it("requires matching passwords on reset", () => {
    const r = resetSchema.safeParse({ new_password: "a".repeat(15), confirm: "b".repeat(15) });
    expect(r.success).toBe(false);
    expect(r.error?.issues[0]?.path).toEqual(["confirm"]);
  });
});
