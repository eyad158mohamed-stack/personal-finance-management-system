import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";
import { renderApp } from "@/test/render";
import { api, problem, server } from "@/test/server";
import { transaction } from "@/test/fixtures";
import { TransactionFormDialog } from "./transaction-form";

function capture(
  method: "post" | "patch",
  path: string,
  reply: () => Response = () => HttpResponse.json(transaction(), { status: 201 }),
) {
  const bodies: unknown[] = [];
  server.use(
    http[method](api(path), async ({ request }) => {
      bodies.push(await request.json());
      return reply();
    }),
  );
  return bodies;
}

describe("TransactionFormDialog", () => {
  it("rejects bad amounts and future dates before calling the API", async () => {
    const bodies = capture("post", "/transactions");
    renderApp(<TransactionFormDialog open onOpenChange={vi.fn()} />);
    await screen.findByRole("option", { name: "Main checking (EGP)" });
    await userEvent.type(screen.getByLabelText("Amount (EGP)"), "12.345");
    const date = screen.getByLabelText("Date");
    await userEvent.clear(date);
    await userEvent.type(date, "2999-01-01");
    await userEvent.click(screen.getByRole("button", { name: "Record expense" }));
    expect(
      await screen.findByText("Use a positive number with up to 2 decimals."),
    ).toBeInTheDocument();
    expect(screen.getByText("The date can't be in the future.")).toBeInTheDocument();
    expect(screen.getByText("Choose a category.")).toBeInTheDocument();
    expect(bodies).toHaveLength(0);
  });

  it("sends a normalised expense and closes", async () => {
    const bodies = capture("post", "/transactions");
    const onOpenChange = vi.fn();
    renderApp(<TransactionFormDialog open onOpenChange={onOpenChange} />);
    await screen.findByRole("option", { name: "Main checking (EGP)" });
    await userEvent.type(screen.getByLabelText("Amount (EGP)"), "1,250.5");
    const date = screen.getByLabelText("Date");
    await userEvent.clear(date);
    await userEvent.type(date, "2026-01-15");
    await userEvent.selectOptions(screen.getByLabelText("Category"), "Groceries");
    await userEvent.type(screen.getByLabelText("Description"), "  Market  ");
    await userEvent.click(screen.getByRole("button", { name: "Record expense" }));
    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
    expect(bodies).toEqual([
      {
        type: "expense",
        amount: "1250.5",
        account_id: "a1",
        category_id: "c-food",
        date: "2026-01-15",
        description: "Market",
        notes: null,
      },
    ]);
  });

  it("only offers categories of the chosen type", async () => {
    renderApp(<TransactionFormDialog open onOpenChange={vi.fn()} />);
    await screen.findByRole("option", { name: "Groceries" });
    expect(screen.queryByRole("option", { name: "Salary" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("radio", { name: "Income" }));
    expect(await screen.findByRole("option", { name: "Salary" })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "Groceries" })).not.toBeInTheDocument();
  });

  it("patches only the changed fields", async () => {
    const bodies = capture("patch", "/transactions/t1", () =>
      HttpResponse.json(transaction({ amount: "50.00" })),
    );
    const onOpenChange = vi.fn();
    renderApp(
      <TransactionFormDialog open onOpenChange={onOpenChange} transaction={transaction()} />,
    );
    const amount = await screen.findByLabelText("Amount (EGP)");
    await userEvent.clear(amount);
    await userEvent.type(amount, "50");
    await userEvent.click(screen.getByRole("button", { name: "Save transaction" }));
    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
    expect(bodies).toEqual([{ amount: "50" }]);
  });

  it("maps a backend field error onto the form", async () => {
    capture("post", "/transactions", () =>
      problem(422, "date_in_future", "The date is in the future.", [
        {
          location: "body",
          field: "date",
          code: "date_in_future",
          message: "The date can't be after today in your time zone.",
        },
      ]),
    );
    renderApp(<TransactionFormDialog open onOpenChange={vi.fn()} />);
    await screen.findByRole("option", { name: "Main checking (EGP)" });
    await userEvent.type(screen.getByLabelText("Amount (EGP)"), "10");
    await userEvent.selectOptions(screen.getByLabelText("Category"), "Groceries");
    await userEvent.click(screen.getByRole("button", { name: "Record expense" }));
    expect(
      await screen.findByText("The date can't be after today in your time zone."),
    ).toBeInTheDocument();
  });
});
