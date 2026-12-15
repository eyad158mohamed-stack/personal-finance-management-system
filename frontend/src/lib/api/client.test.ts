import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";
import { tokens } from "@/lib/auth/tokens";
import { api as url, problem, server } from "@/test/server";
import { api, fetchAll, refreshSession, setSessionExpiredHandler } from "./client";
import { ApiError } from "./errors";

const pair = (n: number) => ({
  access_token: `access-${n}`,
  refresh_token: `refresh-${n}`,
  token_type: "bearer" as const,
  expires_in: 900,
});

describe("api client", () => {
  it("sends the bearer token and JSON, and parses the response", async () => {
    tokens.set(pair(1));
    let seen: { auth: string | null; type: string | null; body: unknown } | null = null;
    server.use(
      http.post(url("/accounts"), async ({ request }) => {
        seen = {
          auth: request.headers.get("Authorization"),
          type: request.headers.get("Content-Type"),
          body: await request.json(),
        };
        return HttpResponse.json({ id: "x" }, { status: 201 });
      }),
    );
    await expect(api("/api/v1/accounts", { method: "POST", body: { name: "A" } })).resolves.toEqual(
      { id: "x" },
    );
    expect(seen).toEqual({
      auth: "Bearer access-1",
      type: "application/json",
      body: { name: "A" },
    });
  });

  it("drops empty query values", async () => {
    tokens.set(pair(1));
    let query = "";
    server.use(
      http.get(url("/transactions"), ({ request }) => {
        query = new URL(request.url).search;
        return HttpResponse.json({ items: [], total: 0 });
      }),
    );
    await api("/api/v1/transactions", {
      query: { q: "", type: undefined, page: 2, sort: "-date" },
    });
    expect(query).toBe("?page=2&sort=-date");
  });

  it("turns problem responses into ApiError", async () => {
    tokens.set(pair(1));
    server.use(http.delete(url("/accounts/a1"), () => problem(409, "account_in_use", "In use.")));
    const err = await api("/api/v1/accounts/a1", { method: "DELETE" }).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).code).toBe("account_in_use");
    expect((err as ApiError).status).toBe(409);
  });

  it("reports network failures as network errors", async () => {
    tokens.set(pair(1));
    server.use(http.get(url("/accounts"), () => HttpResponse.error()));
    const err = (await api("/api/v1/accounts").catch((e: unknown) => e)) as ApiError;
    expect(err.isNetwork).toBe(true);
  });

  it("refreshes once on 401 and retries with the new token", async () => {
    tokens.set(pair(1));
    const auths: (string | null)[] = [];
    server.use(
      http.get(url("/accounts"), ({ request }) => {
        auths.push(request.headers.get("Authorization"));
        return request.headers.get("Authorization") === "Bearer access-2"
          ? HttpResponse.json([])
          : problem(401, "authentication_failed", "x");
      }),
      http.post(url("/auth/refresh"), () => HttpResponse.json(pair(2))),
    );
    await api("/api/v1/accounts");
    expect(auths).toEqual(["Bearer access-1", "Bearer access-2"]);
    expect(tokens.refresh).toBe("refresh-2");
  });

  it("shares one refresh between concurrent callers (rotation reuse would revoke the session)", async () => {
    tokens.set({ ...pair(1), expires_in: 1 }); // already stale (30 s margin)
    let refreshes = 0;
    server.use(
      http.post(url("/auth/refresh"), async () => {
        refreshes++;
        await new Promise((r) => setTimeout(r, 20));
        return HttpResponse.json(pair(2));
      }),
      http.get(url("/accounts"), () => HttpResponse.json([])),
      http.get(url("/categories"), () => HttpResponse.json([])),
    );
    await Promise.all([
      api("/api/v1/accounts"),
      api("/api/v1/categories"),
      api("/api/v1/accounts"),
    ]);
    expect(refreshes).toBe(1);
  });

  it("ends the session when the refresh token is rejected", async () => {
    tokens.set({ ...pair(1), expires_in: 1 });
    const expired = vi.fn();
    setSessionExpiredHandler(expired);
    server.use(http.post(url("/auth/refresh"), () => problem(401, "authentication_failed", "x")));
    const err = (await api("/api/v1/accounts").catch((e: unknown) => e)) as ApiError;
    expect(err.code).toBe("session_expired");
    expect(expired).toHaveBeenCalledOnce();
    expect(tokens.refresh).toBeNull();
    setSessionExpiredHandler(null);
  });

  it("keeps the refresh token when the refresh fails on the network", async () => {
    tokens.set({ ...pair(1), expires_in: 1 });
    server.use(http.post(url("/auth/refresh"), () => HttpResponse.error()));
    await expect(refreshSession()).rejects.toMatchObject({ code: "network_error" });
    expect(tokens.refresh).toBe("refresh-1");
  });

  it("does not attach tokens to public endpoints", async () => {
    tokens.set(pair(1));
    let auth: string | null = "unset";
    server.use(
      http.post(url("/auth/sign-in"), ({ request }) => {
        auth = request.headers.get("Authorization");
        return HttpResponse.json(pair(3));
      }),
    );
    await api("/api/v1/auth/sign-in", { method: "POST", body: {}, auth: false });
    expect(auth).toBeNull();
  });

  it("fetchAll walks pages until the total is reached", async () => {
    tokens.set(pair(1));
    const pages: string[] = [];
    server.use(
      http.get(url("/accounts"), ({ request }) => {
        const p = Number(new URL(request.url).searchParams.get("page"));
        pages.push(String(p));
        const items = p === 1 ? Array.from({ length: 100 }, (_, i) => i) : [100, 101];
        return HttpResponse.json({ items, total: 102 });
      }),
    );
    expect(await fetchAll<number>("/api/v1/accounts")).toHaveLength(102);
    expect(pages).toEqual(["1", "2"]);
  });
});
