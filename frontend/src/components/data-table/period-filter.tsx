"use client";

import { format, parse, startOfMonth, subDays } from "date-fns";
import { CalendarDays } from "lucide-react";
import { useState } from "react";
import type { DateRange } from "react-day-picker";

import { Button } from "@/components/ui/button";
import { Calendar } from "@/components/ui/calendar";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { formatDate, zonedParts } from "@/lib/format";
import { cn } from "@/lib/utils";

/** A period as calendar days (`yyyy-MM-dd`), both ends included; either may be open. */
export type Period = { from?: string; to?: string };

const toDate = (day: string | undefined) =>
  day ? parse(day, "yyyy-MM-dd", new Date()) : undefined;
const toDay = (date: Date | undefined) => (date ? format(date, "yyyy-MM-dd") : undefined);
const show = (day: string) => formatDate(`${day}T12:00:00Z`);

/** « Du 01/12/2026 au 15/12/2026 », « Depuis le 01/12/2026 », « Jusqu'au 15/12/2026 ». */
export function periodLabel({ from, to }: Period): string | null {
  if (from && to) return from === to ? `Le ${show(from)}` : `Du ${show(from)} au ${show(to)}`;
  if (from) return `Depuis le ${show(from)}`;
  if (to) return `Jusqu'au ${show(to)}`;
  return null;
}

/** Toolbar filter: a few presets and a range calendar (no future days). */
export function PeriodFilter({
  value,
  onValueChange,
  title = "Période",
}: {
  value: Period;
  onValueChange: (value: Period) => void;
  title?: string;
}) {
  const [open, setOpen] = useState(false);
  // « Today » in the business time zone, read when the popover opens.
  const [today, setToday] = useState<Date>(() => new Date(0));
  const changeOpen = (next: boolean) => {
    if (next) setToday(toDate(zonedParts(new Date()).day) ?? new Date());
    setOpen(next);
  };
  const active = Boolean(value.from || value.to);
  const choose = (period: Period) => {
    onValueChange(period);
    setOpen(false);
  };
  const presets: { label: string; period: Period }[] = [
    { label: "Aujourd'hui", period: { from: toDay(today), to: toDay(today) } },
    { label: "7 derniers jours", period: { from: toDay(subDays(today, 6)), to: toDay(today) } },
    { label: "30 derniers jours", period: { from: toDay(subDays(today, 29)), to: toDay(today) } },
    { label: "Ce mois-ci", period: { from: toDay(startOfMonth(today)), to: toDay(today) } },
  ];
  const range: DateRange | undefined = active
    ? { from: toDate(value.from), to: toDate(value.to) }
    : undefined;

  return (
    <Popover open={open} onOpenChange={changeOpen}>
      <PopoverTrigger asChild>
        <Button variant="outline" className={cn(active && "border-ring")}>
          <CalendarDays className="text-muted-foreground" strokeWidth={1.5} aria-hidden />
          {title}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-auto gap-0 p-0">
        <div className="flex flex-col sm:flex-row">
          <ul className="flex flex-wrap gap-1 border-b border-border p-2 sm:w-44 sm:flex-col sm:border-r sm:border-b-0">
            {presets.map((preset) => (
              <li key={preset.label}>
                <Button
                  variant="ghost"
                  size="sm"
                  className="w-full justify-start"
                  onClick={() => choose(preset.period)}
                >
                  {preset.label}
                </Button>
              </li>
            ))}
            {active ? (
              <li>
                <Button
                  variant="ghost"
                  size="sm"
                  className="w-full justify-start text-muted-foreground"
                  onClick={() => choose({})}
                >
                  Toutes les dates
                </Button>
              </li>
            ) : null}
          </ul>
          <Calendar
            mode="range"
            selected={range}
            defaultMonth={range?.from ?? today}
            disabled={{ after: today }}
            onSelect={(next) => onValueChange({ from: toDay(next?.from), to: toDay(next?.to) })}
          />
        </div>
      </PopoverContent>
    </Popover>
  );
}
