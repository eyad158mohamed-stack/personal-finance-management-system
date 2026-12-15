import { screen } from "@testing-library/react";
import { http } from "msw";
import { describe, expect, it } from "vitest";
import { renderApp } from "@/test/render";
import { api, problem, server } from "@/test/server";
import { GuestOnly, RequireAuth } from "./guards";

const routes = [
  { element: <RequireAuth />, children: [{ path: "/", element: <p>Private overview</p> }] },
  { element: <GuestOnly />, children: [{ path: "/sign-in", element: <p>Sign-in screen</p> }] },
];

describe("route guards", () => {
  it("sends visitors without a session to sign-in", async () => {
    const { router } = renderApp(<></>, { auth: false, routes });
    expect(await screen.findByText("Sign-in screen")).toBeInTheDocument();
    expect(router.state.location.state).toEqual({ from: "/" });
  });

  it("lets a signed-in user through", async () => {
    renderApp(<></>, { routes });
    expect(await screen.findByText("Private overview")).toBeInTheDocument();
  });

  it("treats a revoked session as signed out", async () => {
    server.use(
      http.get(api("/users/me"), () => problem(401, "authentication_failed", "x")),
      http.post(api("/auth/refresh"), () => problem(401, "authentication_failed", "x")),
    );
    renderApp(<></>, { routes });
    expect(await screen.findByText("Sign-in screen")).toBeInTheDocument();
  });

  it("keeps signed-in users away from sign-in", async () => {
    renderApp(<></>, { route: "/sign-in", routes });
    expect(await screen.findByText("Private overview")).toBeInTheDocument();
  });
});
