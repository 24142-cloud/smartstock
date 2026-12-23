"use client";

import { Check, ListFilter } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";

export type FilterOption = { value: string; label: string; count?: number };

/** Filter popover: tick one or several values; the active values show as chips. */
export function DataTableFacetedFilter({
  title,
  options,
  selected,
  onSelectedChange,
}: {
  title: string;
  options: FilterOption[];
  selected: string[];
  onSelectedChange: (values: string[]) => void;
}) {
  const toggle = (value: string) =>
    onSelectedChange(
      selected.includes(value) ? selected.filter((item) => item !== value) : [...selected, value],
    );

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button variant="outline" className={cn(selected.length > 0 && "border-primary/40")}>
          <ListFilter className="text-muted-foreground" strokeWidth={1.75} aria-hidden />
          {title}
          {selected.length > 0 ? (
            <span className="rounded-sm bg-primary-subtle px-1 text-xs font-medium text-primary tabular-nums">
              {selected.length}
            </span>
          ) : null}
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-56 p-0" align="start">
        <Command>
          <CommandInput placeholder={title} />
          <CommandList>
            <CommandEmpty>Aucun résultat.</CommandEmpty>
            <CommandGroup>
              {options.map((option) => {
                const checked = selected.includes(option.value);
                return (
                  <CommandItem
                    key={option.value}
                    value={option.label}
                    onSelect={() => toggle(option.value)}
                    aria-checked={checked}
                  >
                    <span
                      className={cn(
                        "flex size-4 items-center justify-center rounded-sm border border-input",
                        checked && "border-primary bg-primary text-primary-foreground",
                      )}
                      aria-hidden
                    >
                      {checked ? <Check className="size-3" strokeWidth={2.5} /> : null}
                    </span>
                    <span className="truncate">{option.label}</span>
                    {option.count !== undefined ? (
                      <span className="ml-auto text-xs text-muted-foreground tabular-nums">
                        {option.count}
                      </span>
                    ) : null}
                  </CommandItem>
                );
              })}
            </CommandGroup>
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
}
