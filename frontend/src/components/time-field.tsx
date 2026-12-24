"use client";

import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

/** « 14:05 »: hours 00–23, minutes 00–59. */
export const TIME_PATTERN = /^([01]\d|2[0-3]):[0-5]\d$/;

/** What is typed, as « HH:MM » in progress: digits only, the colon added after the hours. */
export function maskTime(raw: string): string {
  const digits = raw.replace(/\D/g, "").slice(0, 4);
  return digits.length > 2 ? `${digits.slice(0, 2)}:${digits.slice(2)}` : digits;
}

/**
 * Completes a short entry when the field is left: « 9 » → 09:00, « 14 » → 14:00,
 * « 930 » → 09:30, « 1405 » → 14:05. Anything else is kept as is for validation to flag.
 */
export function completeTime(value: string): string {
  const digits = value.replace(/\D/g, "");
  let hours: string;
  let minutes: string;
  if (digits.length <= 2) [hours, minutes] = [digits, "00"];
  else if (digits.length === 3) [hours, minutes] = [digits.slice(0, 1), digits.slice(1)];
  else [hours, minutes] = [digits.slice(0, 2), digits.slice(2, 4)];
  if (!digits) return value;
  const candidate = `${hours.padStart(2, "0")}:${minutes}`;
  return TIME_PATTERN.test(candidate) ? candidate : value;
}

/**
 * A time of day, always on 24 hours in French format (« 14:05 »). The native
 * `<input type="time">` follows the browser's language (« 2:05 PM » in English).
 */
export function TimeField({
  value,
  onValueChange,
  onBlur,
  className,
  ref,
  ...props
}: Omit<React.ComponentProps<"input">, "value" | "onChange" | "type"> & {
  value: string;
  onValueChange: (value: string) => void;
}) {
  return (
    <Input
      {...props}
      ref={ref}
      type="text"
      inputMode="numeric"
      autoComplete="off"
      placeholder="HH:MM"
      maxLength={5}
      value={value}
      onChange={(event) => onValueChange(maskTime(event.target.value))}
      onBlur={(event) => {
        onValueChange(completeTime(event.target.value));
        onBlur?.(event);
      }}
      className={cn("tabular-nums", className)}
    />
  );
}
