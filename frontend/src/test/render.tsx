import { QueryClientProvider } from "@tanstack/react-query";
import { render, type RenderResult } from "@testing-library/react";
import type { ReactElement } from "react";
import { createMemoryRouter, RouterProvider, type RouteObject } from "react-router";
import { Toaster } from "sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AuthProvider } from "@/lib/auth/auth-context";
import { tokens } from "@/lib/auth/tokens";
import { createQueryClient, keys } from "@/lib/query/client";
import { user as fixtureUser } from "./fixtures";

export function signedIn(): void {
  tokens.set({
    access_token: "test-access",
    refresh_token: "test-refresh",
    token_type: "bearer",
    expires_in: 900,
  });
}

interface Options {
  route?: string;
  routes?: RouteObject[];
  /** Start with a session and a cached profile (default true). */
  auth?: boolean;
}

export function renderApp(ui: ReactElement, { route = "/", routes, auth = true }: Options = {}) {
  const client = createQueryClient();
  client.setDefaultOptions({ queries: { ...client.getDefaultOptions().queries, retry: false } });
  if (auth) {
    signedIn();
    client.setQueryData(keys.me, fixtureUser);
  }
  const router = createMemoryRouter(routes ?? [{ path: "*", element: ui }], {
    initialEntries: [route],
  });
  const result: RenderResult = render(
    <QueryClientProvider client={client}>
      <TooltipProvider>
        <AuthProvider>
          <RouterProvider router={router} />
        </AuthProvider>
        <Toaster />
      </TooltipProvider>
    </QueryClientProvider>,
  );
  return { ...result, client, router };
}
