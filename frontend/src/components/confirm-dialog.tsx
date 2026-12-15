import { AlertDialog as A } from "radix-ui";
import type { ReactNode } from "react";
import { Button } from "./ui/button";

interface ConfirmDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description: ReactNode;
  confirmLabel: string;
  onConfirm: () => void;
  pending?: boolean;
  /** Keeps the confirm button disabled until the dialog's own inputs are complete. */
  confirmDisabled?: boolean;
  tone?: "danger" | "primary";
  children?: ReactNode;
}

/** Destructive or irreversible actions. Focus starts on Cancel. */
export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  confirmLabel,
  onConfirm,
  pending,
  confirmDisabled,
  tone = "danger",
  children,
}: ConfirmDialogProps) {
  return (
    <A.Root open={open} onOpenChange={onOpenChange}>
      <A.Portal>
        <A.Overlay className="data-[state=open]:animate-in fixed inset-0 z-50 bg-black/60" />
        <A.Content className="border-line bg-surface shadow-pop data-[state=open]:animate-in fixed top-1/2 left-1/2 z-50 w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-xl border p-5">
          <A.Title className="font-display text-fg text-lg font-semibold">{title}</A.Title>
          <A.Description asChild>
            <div className="text-fg-muted mt-2 text-[13px] leading-relaxed">{description}</div>
          </A.Description>
          {children}
          <div className="mt-5 flex justify-end gap-2">
            <A.Cancel asChild>
              <Button variant="secondary" disabled={pending}>
                Cancel
              </Button>
            </A.Cancel>
            <Button
              variant={tone === "danger" ? "danger" : "primary"}
              loading={pending}
              disabled={confirmDisabled || pending}
              onClick={(e) => {
                e.preventDefault();
                onConfirm();
              }}
            >
              {confirmLabel}
            </Button>
          </div>
        </A.Content>
      </A.Portal>
    </A.Root>
  );
}
