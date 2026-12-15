import { AlertTriangle, RefreshCw, WifiOff } from "lucide-react";
import type { ReactNode } from "react";
import { ApiError, errorMessage } from "@/lib/api/errors";
import { cn } from "@/lib/utils";
import { Button } from "./ui/button";

export function EmptyState({
  icon,
  title,
  description,
  action,
  className,
}: {
  icon: ReactNode;
  title: string;
  description?: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn("flex flex-col items-center justify-center px-6 py-12 text-center", className)}
    >
      <div className="border-line bg-raised text-fg-muted mb-3 grid size-11 place-items-center rounded-lg border [&_svg]:size-5">
        {icon}
      </div>
      <p className="text-fg text-sm font-medium">{title}</p>
      {description ? (
        <p className="text-fg-muted mt-1 max-w-sm text-[13px]">{description}</p>
      ) : null}
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  );
}

export function ErrorState({
  error,
  onRetry,
  className,
}: {
  error: unknown;
  onRetry?: () => void;
  className?: string;
}) {
  const offline = error instanceof ApiError && error.isNetwork;
  return (
    <div
      role="alert"
      className={cn("flex flex-col items-center px-6 py-10 text-center", className)}
    >
      <div className="bg-negative-soft text-negative mb-3 grid size-11 place-items-center rounded-lg [&_svg]:size-5">
        {offline ? <WifiOff /> : <AlertTriangle />}
      </div>
      <p className="text-fg text-sm font-medium">
        {offline ? "You're offline or the server is unreachable" : "This couldn't be loaded"}
      </p>
      <p className="text-fg-muted mt-1 max-w-sm text-[13px]">{errorMessage(error)}</p>
      {onRetry ? (
        <Button variant="secondary" size="sm" className="mt-4" onClick={onRetry}>
          <RefreshCw /> Try again
        </Button>
      ) : null}
    </div>
  );
}
