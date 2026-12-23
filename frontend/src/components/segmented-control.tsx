"use client";

import { ToggleGroup as ToggleGroupPrimitive } from "radix-ui";

import { cn } from "@/lib/utils";

export type SegmentOption<T extends string> = { value: T; label: string };

/**
 * One choice among a few (Entrée / Sortie / Ajustement, 7 j · 30 j · 90 j · 12 mois).
 * Always has a value: clicking the active segment does not clear it.
 */
export function SegmentedControl<T extends string>({
  options,
  value,
  onValueChange,
  label,
  className,
}: {
  options: ReadonlyArray<SegmentOption<T>>;
  value: T;
  onValueChange: (value: T) => void;
  /** Accessible name of the group. */
  label: string;
  className?: string;
}) {
  return (
    <ToggleGroupPrimitive.Root
      type="single"
      value={value}
      onValueChange={(next) => {
        if (next) onValueChange(next as T);
      }}
      aria-label={label}
      className={cn("inline-flex h-9 items-center gap-0.5 rounded-full bg-muted p-1", className)}
    >
      {options.map((option) => (
        <ToggleGroupPrimitive.Item
          key={option.value}
          value={option.value}
          className={cn(
            "inline-flex h-full flex-1 items-center justify-center rounded-full px-3.5 text-[0.8125rem] font-semibold whitespace-nowrap text-muted-foreground transition-colors duration-200 ease-out outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring",
            // Pill segments: the selected one is a plum pill with white text.
            "data-[state=on]:bg-primary data-[state=on]:text-primary-foreground data-[state=on]:shadow-thumb",
          )}
        >
          {option.label}
        </ToggleGroupPrimitive.Item>
      ))}
    </ToggleGroupPrimitive.Root>
  );
}
