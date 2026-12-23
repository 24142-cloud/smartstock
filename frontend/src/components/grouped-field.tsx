import { useId } from "react";

import { GroupedListItem } from "@/components/grouped-list";

import type { ControlProps } from "./form-field";

/**
 * A grouped-list row whose right side is a form control (label left, input right), with
 * its error message under the control, linked for screen readers.
 */
export function GroupedField({
  label,
  description,
  error,
  children,
}: {
  label: string;
  description?: string;
  error?: string;
  children: (control: ControlProps) => React.ReactNode;
}) {
  const id = useId();
  const errorId = `${id}-error`;
  return (
    <GroupedListItem label={label} description={description} controlId={id} className="items-start">
      <div className="flex w-72 max-w-full flex-col gap-1">
        {children({
          id,
          "aria-invalid": error ? true : undefined,
          "aria-describedby": error ? errorId : undefined,
        })}
        {error ? (
          <p id={errorId} className="text-xs text-destructive">
            {error}
          </p>
        ) : null}
      </div>
    </GroupedListItem>
  );
}
