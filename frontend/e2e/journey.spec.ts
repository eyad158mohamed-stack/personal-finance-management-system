import { expect, test, type Page } from "@playwright/test";

/** Disposable user; the journey deletes it at the end. */
const email = `e2e-${Date.now()}@example.com`;
const password = "correct horse battery staple e2e";
const MAILPIT = process.env.MAILPIT_URL ?? "http://127.0.0.1:8025";

async function signIn(page: Page, pwd = password) {
  await page.goto("/sign-in");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(pwd);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("navigation", { name: "Main" }).first()).toBeVisible();
}

async function newItem(page: Page, item: "Expense" | "Income" | "Transfer" | "Account") {
  await page.getByRole("button", { name: "New", exact: true }).first().click();
  await page.getByRole("menuitem", { name: item }).click();
  return page.getByRole("dialog");
}

test.describe.configure({ mode: "serial" });

test("a new user tracks money end to end", async ({ page }) => {
  // Register (signs in automatically).
  await page.goto("/register");
  await page.getByLabel("Full name").fill("E2E Tester");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByLabel("Main currency").selectOption("EGP");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText("Add your first account to get started")).toBeVisible();

  // Two accounts in the same currency.
  let dialog = await newItem(page, "Account");
  await dialog.getByLabel("Name").fill("Checking");
  await dialog.getByLabel("Opening balance").fill("1000");
  await dialog.getByRole("button", { name: "Create account" }).click();
  await expect(dialog).toBeHidden();
  dialog = await newItem(page, "Account");
  await dialog.getByLabel("Name").fill("Savings");
  await dialog.getByLabel("Type").selectOption("Savings");
  await dialog.getByRole("button", { name: "Create account" }).click();
  await expect(dialog).toBeHidden();

  // Income and an expense.
  dialog = await newItem(page, "Income");
  await dialog.getByLabel(/^Amount/).fill("5000");
  await dialog.getByLabel("Account").selectOption({ label: "Checking (EGP)" });
  await dialog.getByLabel("Category").selectOption({ index: 1 });
  await dialog.getByLabel("Description").fill("December salary");
  await dialog.getByRole("button", { name: "Record income" }).click();
  await expect(dialog).toBeHidden();

  dialog = await newItem(page, "Expense");
  await dialog.getByLabel(/^Amount/).fill("250.75");
  await dialog.getByLabel("Account").selectOption({ label: "Checking (EGP)" });
  await dialog.getByLabel("Category").selectOption({ index: 1 });
  await dialog.getByLabel("Description").fill("Groceries run");
  await dialog.getByRole("button", { name: "Record expense" }).click();
  await expect(dialog).toBeHidden();

  // Transfer: not income or spending.
  dialog = await newItem(page, "Transfer");
  await dialog.getByLabel("From").selectOption({ label: "Checking (EGP)" });
  await dialog.getByLabel("To").selectOption({ label: "Savings" });
  await dialog.getByLabel(/^Amount/).fill("1000");
  await dialog.getByLabel("Description").fill("Move to savings");
  await dialog.getByRole("button", { name: "Make transfer" }).click();
  await expect(dialog).toBeHidden();
  await expect(page.getByText("Move to savings")).toBeVisible();

  // Budget for this month.
  await page.goto("/budgets?new=1");
  dialog = page.getByRole("dialog");
  await dialog.getByLabel("Category").selectOption({ index: 1 });
  await dialog.getByLabel("Limit").fill("2000");
  await dialog.getByRole("button", { name: "Create budget" }).click();
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("progressbar").first()).toBeVisible();

  // Dashboard: balance = 1000 + 5000 - 250.75 (transfer moves money, total unchanged).
  await page.getByRole("link", { name: "Overview" }).first().click();
  await expect(page.getByText("5,749.25").first()).toBeVisible();
  await expect(page.getByText("5,000.00").first()).toBeVisible();
  await expect(page.getByText("250.75").first()).toBeVisible();

  // Reports page renders the same performance figures.
  await page.getByRole("link", { name: "Reports" }).first().click();
  await expect(page.getByRole("heading", { name: "Reports" })).toBeVisible();
  await expect(page.getByText("5,000.00").first()).toBeVisible();

  // Edit the expense.
  await page.goto("/transactions");
  await page.getByRole("button", { name: "Groceries run" }).first().click();
  await page.getByRole("dialog").getByRole("button", { name: "Edit" }).click();
  dialog = page.getByRole("dialog");
  await dialog.getByLabel(/^Amount/).fill("300");
  await dialog.getByRole("button", { name: "Save transaction" }).click();
  await expect(page.getByText("300.00").first()).toBeVisible();

  // Sign out, then protected pages redirect to sign-in.
  await page.getByRole("button", { name: "Account menu" }).click();
  await page.getByRole("menuitem", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/sign-in$/);
  await page.goto("/transactions");
  await expect(page).toHaveURL(/\/sign-in$/);
  expect(await page.evaluate(() => sessionStorage.getItem("pfms.session"))).toBeNull();

  // Wrong password: one neutral message.
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("not the right password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("That email and password don't match an account.")).toBeVisible();
});

test("password reset through the emailed link", async ({ page, request }) => {
  const mail = await request.get(`${MAILPIT}/api/v1/messages`).catch(() => null);
  test.skip(!mail?.ok(), "Mailpit is not running");

  await page.goto("/forgot-password");
  await page.getByLabel("Email").fill(email);
  await page.getByRole("button", { name: "Send reset link" }).click();
  await expect(page.getByText(/If that email belongs to an account/)).toBeVisible();

  let token: string | undefined;
  await expect
    .poll(async () => {
      const list = (await (
        await request.get(`${MAILPIT}/api/v1/search?query=to:${encodeURIComponent(email)}`)
      ).json()) as {
        messages: { ID: string }[];
      };
      const id = list.messages[0]?.ID;
      if (!id) return false;
      const msg = (await (await request.get(`${MAILPIT}/api/v1/message/${id}`)).json()) as {
        Text: string;
      };
      token = /Reset token: (\S+)/.exec(msg.Text)?.[1];
      return Boolean(token);
    })
    .toBe(true);

  await page.goto(`/reset-password#token=${token ?? ""}`);
  await expect(page).not.toHaveURL(/token=/); // the token is removed from the address bar
  const newPwd = `${password} renewed`;
  await page.getByLabel("New password", { exact: true }).fill(newPwd);
  await page.getByLabel("Repeat new password").fill(newPwd);
  await page.getByRole("button", { name: "Change password" }).click();
  await expect(page.getByText("Password changed. Sign in with the new one.")).toBeVisible();

  // Sign in with the new password and delete the account.
  await expect(page).toHaveURL(/\/sign-in$/);
  await signIn(page, newPwd);
  await page.goto("/settings");
  await page.getByRole("button", { name: "Delete account" }).click();
  const dialog = page.getByRole("alertdialog");
  await expect(dialog.getByRole("button", { name: "Delete everything" })).toBeDisabled();
  await dialog.getByLabel(/to confirm/).fill(email);
  await dialog.getByLabel("Password", { exact: true }).fill(newPwd);
  await dialog.getByRole("button", { name: "Delete everything" }).click();
  await expect(page).toHaveURL(/\/sign-in$/);

  // The account is gone.
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(newPwd);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("That email and password don't match an account.")).toBeVisible();
});
