import type { FieldValues, Path, UseFormSetError } from "react-hook-form";

import { ApiError } from "@/lib/api/client";
import { applyApiErrors } from "@/lib/api/form-errors";

const firstMessage = (value: unknown) =>
  Array.isArray(value) && typeof value[0] === "string" ? value[0] : undefined;

/**
 * The API's refusal of an order or reception form. Line errors come by position
 * (`{"lines": {"1": {"product": ["…"]}}}`) and go to `lines.1.product`; a message on the
 * whole list (`{"lines": ["…"]}`) goes to the banner; other fields through `fields`.
 * Returns the banner message, or `null` when every message found its field.
 */
export function applyLineErrors<T extends FieldValues>(
  error: unknown,
  setError: UseFormSetError<T>,
  fields: Partial<Record<string, Path<T>>>,
): string | null {
  if (!(error instanceof ApiError)) return applyApiErrors(error, setError, fields);
  const lines = error.errors.lines;
  let placed = false;
  let banner: string | undefined;
  if (lines && typeof lines === "object" && !Array.isArray(lines)) {
    for (const [index, lineErrors] of Object.entries(lines as Record<string, unknown>)) {
      if (!lineErrors || typeof lineErrors !== "object") continue;
      for (const [field, messages] of Object.entries(lineErrors as Record<string, unknown>)) {
        const message = firstMessage(messages);
        if (!message) continue;
        setError(
          `lines.${index}.${field}` as Path<T>,
          { type: "server", message },
          {
            shouldFocus: !placed,
          },
        );
        placed = true;
      }
    }
  } else {
    banner = firstMessage(lines);
  }
  const rest = applyApiErrors(error, setError, fields);
  if (banner) return banner;
  if (placed && rest === error.message) return null;
  return rest;
}
