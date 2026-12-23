"use client";

import { CalendarDays } from "lucide-react";
import { useState } from "react";
import type { Matcher } from "react-day-picker";

import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

/** Date input with a French calendar (weeks start on Monday). Shows « 21/12/2026 ». */
export function DatePicker({
  value,
  onValueChange,
  disabled,
  placeholder = "Choisir une date",
  className,
  ...control
}: {
  value: Date | undefined;
  onValueChange: (value: Date | undefined) => void;
  /** Days that cannot be picked (e.g. `{ after: today }`). */
  disabled?: Matcher | Matcher[];
  placeholder?: string;
  className?: string;
  id?: string;
  "aria-invalid"?: boolean;
  "aria-describedby"?: string;
}) {
  const [open, setOpen] = useState(false);

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          variant="outline"
          className={cn(
            "w-full justify-start px-3 font-normal tabular-nums",
            !value && "text-muted-foreground",
            className,
          )}
          {...control}
        >
          <CalendarDays className="text-muted-foreground" strokeWidth={1.75} aria-hidden />
          {value ? formatDate(value) : placeholder}
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-auto p-0" align="start">
        <Calendar
          mode="single"
          selected={value}
          defaultMonth={value}
          disabled={disabled}
          onSelect={(date) => {
            onValueChange(date);
            setOpen(false);
          }}
        />
      </PopoverContent>
    </Popover>
  );
}
