import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { dashboard } from "@/test/fixtures";
import { renderApp } from "@/test/render";
import { api, server } from "@/test/server";
import { DashboardPage } from "./dashboard-page";

describe("DashboardPage", () => {
  it("shows the figures the API returns, without mixing currencies", async () => {
    renderApp(<DashboardPage />);
    expect(await screen.findByRole("heading", { name: "Overview" })).toBeInTheDocument();
    expect(screen.getAllByText(/8,123\.40/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/3,000\.00/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/1,250\.75/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/1,749\.25/).length).toBeGreaterThan(0);
    expect(screen.queryByText(/USD/)).not.toBeInTheDocument();
  });

  it("invites the user to add an account when there are none", async () => {
    server.use(
      http.get(api("/reports/dashboard"), () =>
        HttpResponse.json(
          dashboard({
            month_summary: { kind: "performance", currencies: [] },
            account_balances: { kind: "balance", totals: [], items: [], total: 0 },
            budget_status: { kind: "performance", items: [], total: 0 },
          }),
        ),
      ),
    );
    renderApp(<DashboardPage />);
    expect(await screen.findByText("Add your first account to get started")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Add an account" })).toHaveAttribute(
      "href",
      "/accounts?new=1",
    );
  });

  it("shows a retryable error and recovers", async () => {
    let calls = 0;
    server.use(
      http.get(api("/reports/dashboard"), () => {
        calls++;
        return calls === 1
          ? HttpResponse.json(
              { code: "internal_error", detail: "boom", status: 500 },
              { status: 500 },
            )
          : HttpResponse.json(dashboard());
      }),
    );
    renderApp(<DashboardPage />);
    const alert = await screen.findByRole("alert");
    await userEvent.click(within(alert).getByRole("button", { name: /try again/i }));
    expect(await screen.findByRole("heading", { name: "Overview" })).toBeInTheDocument();
  });

  it("shows a loading state first", () => {
    renderApp(<DashboardPage />);
    expect(screen.getByRole("status", { name: "Loading overview" })).toBeInTheDocument();
  });
});
