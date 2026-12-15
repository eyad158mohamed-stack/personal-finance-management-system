import { QueryClientProvider } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { Toaster } from "sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AuthProvider } from "@/lib/auth/auth-context";
import { createQueryClient } from "@/lib/query/client";
import { useTheme } from "@/lib/theme";

export function Providers({ children }: { children: ReactNode }) {
  const [client] = useState(createQueryClient);
  const [theme] = useTheme();
  return (
    <QueryClientProvider client={client}>
      <TooltipProvider>
        <AuthProvider>{children}</AuthProvider>
        <Toaster
          theme={theme}
          position="bottom-right"
          closeButton
          toastOptions={{
            classNames: {
              toast: "!bg-overlay !border-line !text-fg !shadow-pop !font-sans",
              description: "!text-fg-muted",
            },
          }}
        />
      </TooltipProvider>
    </QueryClientProvider>
  );
}
