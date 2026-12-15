import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { toast } from "sonner";
import { authApi } from "@/features/auth/api";
import { refreshSession, setSessionExpiredHandler } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import type { UserProfile } from "@/lib/api/types";
import { keys } from "@/lib/query/client";
import { tokens } from "./tokens";

type Status = "checking" | "authenticated" | "anonymous" | "offline";

interface AuthValue {
  status: Status;
  user: UserProfile | undefined;
  signIn: (email: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
  /** Clears the local session without calling the API (after deletion or password change). */
  endSession: (message?: string) => void;
  retry: () => void;
}

const AuthContext = createContext<AuthValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [status, setStatus] = useState<Status>(() => (tokens.refresh ? "checking" : "anonymous"));
  const [attempt, setAttempt] = useState(0);

  const me = useQuery({
    queryKey: keys.me,
    queryFn: authApi.me,
    enabled: status === "authenticated",
    staleTime: 5 * 60_000,
  });

  // Restore a session after a reload from the tab's refresh token.
  useEffect(() => {
    if (status !== "checking") return;
    let cancelled = false;
    const isCancelled = () => cancelled; // read after awaits (a plain check is narrowed away)
    // A still-valid access token from this tab is used as is; otherwise refresh once.
    (tokens.accessStale ? refreshSession() : Promise.resolve(true))
      .then(async (ok) => {
        if (cancelled) return;
        if (!ok) return setStatus("anonymous");
        const profile = await authApi.me(); // api() refreshes once more if this token was revoked
        if (isCancelled()) return;
        qc.setQueryData(keys.me, profile);
        setStatus("authenticated");
      })
      .catch((err: unknown) => {
        if (!cancelled)
          setStatus(err instanceof ApiError && err.isNetwork ? "offline" : "anonymous");
      });
    return () => {
      cancelled = true;
    };
  }, [status, attempt, qc]);

  const endSession = useCallback(
    (message?: string) => {
      tokens.clear();
      qc.clear();
      setStatus("anonymous");
      if (message) toast.info(message);
    },
    [qc],
  );

  useEffect(() => {
    setSessionExpiredHandler(() =>
      endSession("Your session has ended. Sign in again to continue."),
    );
    return () => setSessionExpiredHandler(null);
  }, [endSession]);

  const signIn = useCallback(
    async (email: string, password: string) => {
      tokens.set(await authApi.signIn(email, password));
      qc.clear(); // no data from a previous user may survive
      qc.setQueryData(keys.me, await authApi.me());
      setStatus("authenticated");
    },
    [qc],
  );

  const signOut = useCallback(async () => {
    const refresh = tokens.refresh;
    if (refresh) await authApi.signOut(refresh).catch(() => undefined); // revokes the family; local sign-out happens regardless
    endSession();
  }, [endSession]);

  const value = useMemo<AuthValue>(
    () => ({
      status,
      user: me.data,
      signIn,
      signOut,
      endSession,
      retry: () => {
        setStatus("checking");
        setAttempt((n) => n + 1);
      },
    }),
    [status, me.data, signIn, signOut, endSession],
  );
  return <AuthContext value={value}>{children}</AuthContext>;
}

export function useAuth(): AuthValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

/** The signed-in user's profile; only call below a protected route. */
export function useUser(): UserProfile {
  const { user } = useAuth();
  if (!user) throw new Error("useUser called without a signed-in user");
  return user;
}
