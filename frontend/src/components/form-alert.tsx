import { CircleAlert } from "lucide-react";

/** A form-level error (no field took it): shown above the fields, announced right away. */
export function FormAlert({ message }: { message: string | null | undefined }) {
  if (!message) return null;
  return (
    <p
      role="alert"
      className="flex items-start gap-2 rounded-lg bg-system-red/12 px-3 py-2.5 text-sm text-destructive"
    >
      <CircleAlert className="mt-0.5 size-4 shrink-0" strokeWidth={1.5} aria-hidden />
      {message}
    </p>
  );
}
