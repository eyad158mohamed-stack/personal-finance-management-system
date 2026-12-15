import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { renderApp } from "@/test/render";
import { api, problem, server } from "@/test/server";
import { RegisterPage } from "./register-page";

const routes = [
  { path: "/register", element: <RegisterPage /> },
  { path: "/", element: <p>Home page</p> },
];

describe("RegisterPage", () => {
  it("places backend password policy errors on the password field", async () => {
    server.use(
      http.get(api("/auth/currency-suggestion"), () => HttpResponse.json({ currency: "USD" })),
      http.post(api("/auth/register"), () =>
        problem(422, "password_policy_violation", "The password does not meet the policy.", [
          {
            location: "body",
            field: "password",
            code: "pwd_breached",
            message: "This password appears in a list of breached passwords.",
          },
        ]),
      ),
    );
    renderApp(<RegisterPage />, { auth: false, route: "/register", routes });
    expect(await screen.findByDisplayValue("USD")).toBeInTheDocument(); // backend suggestion applied
    await userEvent.type(screen.getByLabelText("Full name"), "Dana");
    await userEvent.type(screen.getByLabelText("Email"), "dana@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "passwordpassword1");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(
      await screen.findByText("This password appears in a list of breached passwords."),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toHaveAttribute("aria-invalid", "true");
  });

  it("blocks short passwords before calling the API", async () => {
    let called = false;
    server.use(
      http.get(api("/auth/currency-suggestion"), () => HttpResponse.json({ currency: "EGP" })),
      http.post(api("/auth/register"), () => {
        called = true;
        return HttpResponse.json({});
      }),
    );
    renderApp(<RegisterPage />, { auth: false, route: "/register", routes });
    await userEvent.type(screen.getByLabelText("Full name"), "Dana");
    await userEvent.type(screen.getByLabelText("Email"), "dana@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "short");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByText("Use at least 15 characters.")).toBeInTheDocument();
    expect(called).toBe(false);
  });
});
