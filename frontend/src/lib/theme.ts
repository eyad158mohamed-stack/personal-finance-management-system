import { useCallback, useSyncExternalStore } from "react";

export type Theme = "dark" | "light";
const KEY = "pfms.theme"; // preference only; nothing sensitive is stored in localStorage
const listeners = new Set<() => void>();

function read(): Theme {
  return document.documentElement.dataset.theme === "light" ? "light" : "dark";
}

export function setTheme(theme: Theme): void {
  document.documentElement.dataset.theme = theme;
  try {
    localStorage.setItem(KEY, theme);
  } catch {
    /* private mode: the choice lasts for this page only */
  }
  listeners.forEach((l) => l());
}

export function useTheme(): [Theme, (t: Theme) => void] {
  const theme = useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    read,
    (): Theme => "dark",
  );
  return [theme, useCallback((t: Theme) => setTheme(t), [])];
}
