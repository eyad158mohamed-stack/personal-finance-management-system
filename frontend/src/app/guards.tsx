import { Navigate, Outlet, useLocation } from "react-router";
import { ErrorState } from "@/components/states";
import { Logo } from "@/components/logo";
import { ApiError } from "@/lib/api/errors";
import { useAuth } from "@/lib/auth/auth-context";

export function FullScreenLoader() {
  return (
    <div className="grid min-h-dvh place-items-center" role="status" aria-label="Loading">
      <div className="animate-pulse">
        <Logo compact />
      </div>
    </div>
  );
}

/** Pages that need a session. Unauthenticated visitors go to sign-in and come back after. */
export function RequireAuth() {
  const { status, user, retry } = useAuth();
  const location = useLocation();
  if (status === "checking" || (status === "authenticated" && !user)) return <FullScreenLoader />;
  if (status === "offline") {
    return (
      <div className="grid min-h-dvh place-items-center">
        <ErrorState
          error={
            new ApiError({
              status: 0,
              code: "network_error",
              detail: "Can't reach the server. Check your connection and try again.",
            })
          }
          onRetry={retry}
        />
      </div>
    );
  }
  if (status !== "authenticated")
    return <Navigate to="/sign-in" replace state={{ from: location.pathname + location.search }} />;
  return <Outlet />;
}

/** Sign-in and registration: a signed-in user goes straight to the app. */
export function GuestOnly() {
  const { status } = useAuth();
  if (status === "checking") return <FullScreenLoader />;
  if (status === "authenticated") return <Navigate to="/" replace />;
  return <Outlet />;
}
