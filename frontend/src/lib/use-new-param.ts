import { useCallback } from "react";
import { useSearchParams } from "react-router";

/** `?new=<kind>` opens a page's create dialog (used by the global "New" menu). */
export function useNewParam(): [string | null, () => void] {
  const [params, setParams] = useSearchParams();
  const value = params.get("new");
  const clear = useCallback(() => {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        next.delete("new");
        return next;
      },
      { replace: true },
    );
  }, [setParams]);
  return [value, clear];
}
