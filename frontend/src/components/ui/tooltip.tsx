import { Tooltip as T } from "radix-ui";
import type { ReactNode } from "react";

export const TooltipProvider = T.Provider;

export function Tooltip({ content, children }: { content: ReactNode; children: ReactNode }) {
  return (
    <T.Root delayDuration={250}>
      <T.Trigger asChild>{children}</T.Trigger>
      <T.Portal>
        <T.Content
          sideOffset={6}
          className="border-line bg-overlay text-fg shadow-pop z-50 max-w-64 rounded-md border px-2.5 py-1.5 text-xs"
        >
          {content}
        </T.Content>
      </T.Portal>
    </T.Root>
  );
}
