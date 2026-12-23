import { describe, expect, it } from "vitest";

import { cn } from "./utils";

describe("cn", () => {
  it("keeps a custom font size next to a text color", () => {
    expect(cn("text-kpi font-bold", "text-destructive")).toBe(
      "text-kpi font-bold text-destructive",
    );
    expect(cn("text-headline", "text-muted-foreground")).toBe(
      "text-headline text-muted-foreground",
    );
  });

  it("still lets a later font size win", () => {
    expect(cn("text-table", "text-xs")).toBe("text-xs");
  });
});
