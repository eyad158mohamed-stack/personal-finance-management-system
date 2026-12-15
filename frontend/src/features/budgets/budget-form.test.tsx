import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";
import { budget } from "@/test/fixtures";
import { renderApp } from "@/test/render";
import { api, server } from "@/test/server";
import { BudgetFormDialog } from "./budget-form";

describe("BudgetFormDialog", () => {
  it("offers expense categories only and sends the limit", async () => {
    const bodies: unknown[] = [];
    server.use(
      http.post(api("/budgets"), async ({ request }) => {
        bodies.push(await request.json());
        return HttpResponse.json(budget(), { status: 201 });
      }),
    );
    const onOpenChange = vi.fn();
    renderApp(<BudgetFormDialog open onOpenChange={onOpenChange} month="2026-12" />);
    await screen.findByRole("option", { name: "Groceries" });
    expect(screen.queryByRole("option", { name: "Salary" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Create budget" }));
    expect(await screen.findByText("Choose a spending category.")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Category"), "Rent");
    await userEvent.type(screen.getByLabelText("Limit"), "4000");
    await userEvent.click(screen.getByRole("button", { name: "Create budget" }));
    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
    expect(bodies).toEqual([
      { category_id: "c-rent", currency: "EGP", month: "2026-12", amount: "4000" },
    ]);
  });

  it("rejects a zero limit", async () => {
    renderApp(<BudgetFormDialog open onOpenChange={vi.fn()} month="2026-12" />);
    await userEvent.type(screen.getByLabelText("Limit"), "0");
    await userEvent.click(screen.getByRole("button", { name: "Create budget" }));
    expect(await screen.findByText("The limit must be greater than 0.")).toBeInTheDocument();
  });
});
