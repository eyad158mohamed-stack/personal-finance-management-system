import type { ReactNode } from "react";
import { ErrorState } from "@/components/states";
import { Skeleton } from "@/components/ui/skeleton";
import { useLookups } from "@/lib/lookups";

/** Forms compute default values on mount, so they wait until accounts and categories have loaded. */
export function LookupsGate({ children }: { children: ReactNode }) {
  const { isLoading, error, refetch } = useLookups();
  if (error) return <ErrorState error={error} onRetry={refetch} />;
  if (isLoading)
    return (
      <div role="status" aria-label="Loading form" className="flex flex-col gap-4">
        <Skeleton className="h-9" />
        <Skeleton className="h-9" />
        <Skeleton className="h-9" />
      </div>
    );
  return <>{children}</>;
}
