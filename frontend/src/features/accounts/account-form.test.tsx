import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";
import { account } from "@/test/fixtures";
import { renderApp } from "@/test/render";
import { api, problem, server } from "@/test/server";
import { AccountFormDialog } from "./account-form";

describe("AccountFormDialog", () => {
  it("creates an account with a negative opening balance and refreshes the ledger", async () => {
    const bodies: unknown[] = [];
    server.use(
      http.post(api("/accounts"), async ({ request }) => {
        bodies.push(await request.json());
        return HttpResponse.json(account(), { status: 201 });
      }),
    );
    const onOpenChange = vi.fn();
    const { client } = renderApp(<AccountFormDialog open onOpenChange={onOpenChange} />);
    // A cached list that the mutation must mark stale.
    client.setQueryData(["accounts", "all"], [account()]);
    await userEvent.type(screen.getByLabelText("Name"), "Visa");
    await userEvent.selectOptions(screen.getByLabelText("Type"), "Credit card");
    await userEvent.selectOptions(screen.getByLabelText("Currency"), "USD");
    await userEvent.type(screen.getByLabelText("Opening balance"), "-300");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
    expect(bodies).toEqual([
      { name: "Visa", type: "credit_card", currency: "USD", opening_balance: "-300" },
    ]);
    expect(client.getQueryState(["accounts", "all"])?.isInvalidated).toBe(true);
  });

  it("shows a duplicate name on the name field", async () => {
    server.use(
      http.post(api("/accounts"), () =>
        problem(409, "account_name_taken", "You already have an account with this name."),
      ),
    );
    renderApp(<AccountFormDialog open onOpenChange={vi.fn()} />);
    await userEvent.type(screen.getByLabelText("Name"), "Main checking");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(
      await screen.findByText("You already have an account with this name."),
    ).toBeInTheDocument();
  });

  it("locks type and opening balance when editing", () => {
    renderApp(<AccountFormDialog open onOpenChange={vi.fn()} account={account()} />);
    expect(screen.getByLabelText("Type")).toBeDisabled();
    expect(screen.getByLabelText("Opening balance")).toBeDisabled();
    expect(screen.getByLabelText("Name")).toHaveValue("Main checking");
  });
});
