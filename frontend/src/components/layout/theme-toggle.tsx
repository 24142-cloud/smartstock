"use client";

import { Moon, Sun } from "lucide-react";
import { useTheme } from "next-themes";
import { ToggleGroup as ToggleGroupPrimitive } from "radix-ui";
import { useSyncExternalStore } from "react";

import { cn } from "@/lib/utils";

const THEMES = [
  { value: "dark", label: "Sombre", icon: Moon },
  { value: "light", label: "Clair", icon: Sun },
] as const;

const subscribe = () => () => {};

/**
 * « Sombre | Clair » pill switch in the top bar. The selected side is a raised white pill
 * (light lavender in dark mode). Follows the system until the user picks a side.
 */
export function ThemeToggle() {
  const { resolvedTheme, setTheme } = useTheme();
  // The theme is only known in the browser: render no selection on the server.
  const mounted = useSyncExternalStore(
    subscribe,
    () => true,
    () => false,
  );
  const value = mounted ? (resolvedTheme ?? "") : "";

  return (
    <ToggleGroupPrimitive.Root
      type="single"
      value={value}
      onValueChange={(next) => {
        if (next) setTheme(next);
      }}
      aria-label="Thème"
      className="inline-flex h-9 items-center gap-0.5 rounded-full bg-card/55 p-1 dark:bg-muted"
    >
      {THEMES.map((option) => (
        <ToggleGroupPrimitive.Item
          key={option.value}
          value={option.value}
          aria-label={option.label}
          className={cn(
            "inline-flex h-full items-center gap-1.5 rounded-full px-2.5 text-[0.8125rem] font-semibold text-muted-foreground transition-colors duration-200 ease-out outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring sm:px-3",
            "data-[state=on]:bg-card data-[state=on]:text-foreground data-[state=on]:shadow-thumb dark:data-[state=on]:bg-primary dark:data-[state=on]:text-primary-foreground",
          )}
        >
          <option.icon className="size-4" strokeWidth={1.75} aria-hidden />
          <span className="hidden sm:inline">{option.label}</span>
        </ToggleGroupPrimitive.Item>
      ))}
    </ToggleGroupPrimitive.Root>
  );
}
