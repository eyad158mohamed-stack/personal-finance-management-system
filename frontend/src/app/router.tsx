import { lazy, Suspense, type ComponentType } from "react";
import { createBrowserRouter, isRouteErrorResponse, Link, useRouteError } from "react-router";
import { Button } from "@/components/ui/button";
import { ForgotPasswordPage } from "@/features/auth/forgot-password-page";
import { RegisterPage } from "@/features/auth/register-page";
import { ResetPasswordPage } from "@/features/auth/reset-password-page";
import { SignInPage } from "@/features/auth/sign-in-page";
import { AppShell } from "./app-shell";
import { FullScreenLoader, GuestOnly, RequireAuth } from "./guards";
import { PageSkeleton } from "./page-skeleton";

/** Feature pages are split into their own chunks; auth pages load with the entry bundle. */
function page<T extends Record<string, ComponentType>>(load: () => Promise<T>, name: keyof T) {
  const Lazy = lazy(async () => ({ default: (await load())[name] as ComponentType }));
  return (
    <Suspense fallback={<PageSkeleton />}>
      <Lazy />
    </Suspense>
  );
}

export function NotFound() {
  return (
    <div className="grid min-h-[60dvh] place-items-center text-center">
      <div>
        <p className="font-display text-fg-subtle text-5xl font-semibold">404</p>
        <h1 className="mt-3 text-lg font-medium">This page doesn't exist</h1>
        <p className="text-fg-muted mt-1 text-[13px]">The link may be old or mistyped.</p>
        <Button asChild variant="secondary" className="mt-5">
          <Link to="/">Go to overview</Link>
        </Button>
      </div>
    </div>
  );
}

/** Last-resort screen for a render error, so the app never shows a blank page. */
function RouteError() {
  const error = useRouteError();
  const notFound = isRouteErrorResponse(error) && error.status === 404;
  return (
    <div className="grid min-h-dvh place-items-center px-6 text-center">
      <div>
        <h1 className="font-display text-2xl font-semibold">
          {notFound ? "This page doesn't exist" : "Something broke on this page"}
        </h1>
        <p className="text-fg-muted mt-2 text-[13px]">
          {notFound
            ? "The link may be old or mistyped."
            : "Reload the page. If it keeps happening, go back to the overview."}
        </p>
        <div className="mt-5 flex justify-center gap-2">
          <Button variant="secondary" onClick={() => window.location.reload()}>
            Reload
          </Button>
          <Button asChild>
            <a href="/">Go to overview</a>
          </Button>
        </div>
      </div>
    </div>
  );
}

export const router = createBrowserRouter([
  {
    errorElement: <RouteError />,
    children: [
      {
        element: <GuestOnly />,
        children: [
          { path: "/sign-in", element: <SignInPage /> },
          { path: "/register", element: <RegisterPage /> },
        ],
      },
      { path: "/forgot-password", element: <ForgotPasswordPage /> },
      { path: "/reset-password", element: <ResetPasswordPage /> },
      {
        element: <RequireAuth />,
        hydrateFallbackElement: <FullScreenLoader />,
        children: [
          {
            element: <AppShell />,
            children: [
              {
                index: true,
                element: page(() => import("@/features/dashboard/dashboard-page"), "DashboardPage"),
              },
              {
                path: "accounts",
                element: page(() => import("@/features/accounts/accounts-page"), "AccountsPage"),
              },
              {
                path: "accounts/:id",
                element: page(
                  () => import("@/features/accounts/account-detail-page"),
                  "AccountDetailPage",
                ),
              },
              {
                path: "transactions",
                element: page(
                  () => import("@/features/transactions/transactions-page"),
                  "TransactionsPage",
                ),
              },
              {
                path: "transfers",
                element: page(() => import("@/features/transfers/transfers-page"), "TransfersPage"),
              },
              {
                path: "budgets",
                element: page(() => import("@/features/budgets/budgets-page"), "BudgetsPage"),
              },
              {
                path: "reports",
                element: page(() => import("@/features/reports/reports-page"), "ReportsPage"),
              },
              {
                path: "categories",
                element: page(
                  () => import("@/features/categories/categories-page"),
                  "CategoriesPage",
                ),
              },
              {
                path: "settings",
                element: page(() => import("@/features/settings/settings-page"), "SettingsPage"),
              },
              { path: "*", element: <NotFound /> },
            ],
          },
        ],
      },
    ],
  },
]);
