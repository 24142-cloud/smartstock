import type { FieldValues, Path, UseFormSetError } from "react-hook-form";

import { ApiError, fieldError } from "./client";

/**
 * Puts the API's field errors on the matching form fields (`fields` maps API names to form
 * names). Returns the message to show above the form when no field took it.
 */
export function applyApiErrors<T extends FieldValues>(
  error: unknown,
  setError: UseFormSetError<T>,
  fields: Partial<Record<string, Path<T>>>,
): string | null {
  if (!(error instanceof ApiError)) return "Une erreur inattendue est survenue. Réessayez.";
  let placed = false;
  for (const [apiField, formField] of Object.entries(fields)) {
    const message = formField ? fieldError(error.errors, apiField) : undefined;
    if (message && formField) {
      setError(formField, { type: "server", message }, { shouldFocus: !placed });
      placed = true;
    }
  }
  // A message shown under its field needs no banner (validation errors, or a 409 such as
  // « Stock insuffisant » attached to `quantity`).
  if (placed) return null;
  return fieldError(error.errors, "non_field_errors") ?? error.message;
}
