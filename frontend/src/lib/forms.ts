import type { FieldValues, Path, UseFormSetError } from "react-hook-form";
import { toast } from "sonner";
import { ApiError, errorMessage } from "@/lib/api/errors";

/**
 * Shows a failed mutation: backend field errors go next to their fields (when the form has
 * that field), everything else becomes a toast. Returns true if any field error was placed.
 */
export function showFormError<T extends FieldValues>(
  error: unknown,
  setError: UseFormSetError<T>,
  fields: readonly Path<T>[],
  rename: Partial<Record<string, Path<T>>> = {},
): boolean {
  let placed = false;
  if (error instanceof ApiError) {
    for (const fe of error.fieldErrors) {
      const name = rename[fe.field] ?? (fe.field as Path<T>);
      if (fields.includes(name)) {
        setError(name, { type: fe.code, message: fe.message }, { shouldFocus: !placed });
        placed = true;
      }
    }
  }
  if (!placed) toast.error(errorMessage(error));
  return placed;
}
