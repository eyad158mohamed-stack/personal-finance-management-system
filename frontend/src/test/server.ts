import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { account, categories, dashboard, page, transaction, user } from "./fixtures";

export const api = (path: string) => `http://localhost:3000/api/v1${path}`;

export const problem = (status: number, code: string, detail: string, errors?: unknown[]) =>
  HttpResponse.json(
    { type: "about:blank", title: "", status, detail, code, ...(errors ? { errors } : {}) },
    {
      status,
      headers: { "Content-Type": "application/problem+json" },
    },
  );

/** A signed-in user with one account; tests override what they need. */
export const defaultHandlers = [
  http.get(api("/users/me"), () => HttpResponse.json(user)),
  http.get(api("/accounts"), () => HttpResponse.json(page([account()]))),
  http.get(api("/categories"), () => HttpResponse.json(page(categories))),
  http.get(api("/transactions"), () => HttpResponse.json(page([transaction()]))),
  http.get(api("/transfers"), () => HttpResponse.json(page([]))),
  http.get(api("/budgets"), () => HttpResponse.json(page([]))),
  http.get(api("/reports/dashboard"), () => HttpResponse.json(dashboard())),
  http.get(api("/reports/monthly-trend"), () =>
    HttpResponse.json({
      kind: "performance",
      currencies: [
        { currency: "EGP", months: [{ month: "2026-12", income: "3000.00", expenses: "1250.75" }] },
      ],
    }),
  ),
  http.get(api("/reports/spending-by-category"), () =>
    HttpResponse.json({
      kind: "performance",
      totals: [],
      items: [],
      total: 0,
      page: 1,
      page_size: 100,
    }),
  ),
  http.get(api("/reports/balances"), () =>
    HttpResponse.json({
      kind: "balance",
      totals: [],
      items: [],
      total: 0,
      page: 1,
      page_size: 100,
    }),
  ),
];

export const server = setupServer(...defaultHandlers);
