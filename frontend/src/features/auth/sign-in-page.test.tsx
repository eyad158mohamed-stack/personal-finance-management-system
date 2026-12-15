import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";
import { tokens } from "@/lib/auth/tokens";
import { renderApp } from "@/test/render";
import { api, problem, server } from "@/test/server";
import { SignInPage } from "./sign-in-page";

const routes = [
  { path: "/sign-in", element: <SignInPage /> },
  { path: "/", element: <p>Home page</p> },
];

describe("SignInPage", () => {
  it("validates required fields on the client", async () => {
    renderApp(<SignInPage />, { auth: false, route: "/sign-in", routes });
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Enter your email address.")).toBeInTheDocument();
    expect(screen.getByText("Enter your password.")).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveAttribute("aria-invalid", "true");
  });

  it("shows one neutral message for bad credentials", async () => {
    server.use(
      http.post(api("/auth/sign-in"), () =>
        problem(401, "authentication_failed", "Authentication failed."),
      ),
    );
    renderApp(<SignInPage />, { auth: false, route: "/sign-in", routes });
    await userEvent.type(screen.getByLabelText("Email"), "dana@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "wrong password here");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "That email and password don't match an account.",
    );
    expect(tokens.refresh).toBeNull();
  });

  it("explains rate limiting", async () => {
    server.use(
      http.post(api("/auth/sign-in"), () =>
        HttpResponse.json(
          { code: "rate_limited", detail: "Too many requests." },
          { status: 429, headers: { "Retry-After": "300" } },
        ),
      ),
    );
    renderApp(<SignInPage />, { auth: false, route: "/sign-in", routes });
    await userEvent.type(screen.getByLabelText("Email"), "dana@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "whatever");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Try again in 5 minutes");
  });

  it("stores the session and goes home on success", async () => {
    server.use(
      http.post(api("/auth/sign-in"), () =>
        HttpResponse.json({
          access_token: "a",
          refresh_token: "r",
          token_type: "bearer",
          expires_in: 900,
        }),
      ),
    );
    renderApp(<SignInPage />, { auth: false, route: "/sign-in", routes });
    await userEvent.type(screen.getByLabelText("Email"), "dana@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "correct horse battery");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Home page")).toBeInTheDocument();
    expect(tokens.refresh).toBe("r");
    expect(JSON.parse(sessionStorage.getItem("pfms.session") ?? "{}")).toMatchObject({
      refresh: "r",
    });
    expect(localStorage.getItem("pfms.session")).toBeNull();
  });
});
