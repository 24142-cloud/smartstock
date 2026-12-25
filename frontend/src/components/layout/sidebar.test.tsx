import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { TooltipProvider } from "@/components/ui/tooltip";

import { SidebarNav } from "./sidebar";

function renderNav(role: "ADMIN" | "MANAGER", includeUnbuilt = false) {
  render(
    <TooltipProvider>
      <SidebarNav
        role={role}
        pathname="/utilisateurs"
        alertCount={3}
        includeUnbuilt={includeUnbuilt}
      />
    </TooltipProvider>,
  );
  return screen.getByRole("navigation", { name: "Navigation principale" });
}

describe("SidebarNav", () => {
  it("hides the Administration entries from a gestionnaire", () => {
    const nav = renderNav("MANAGER", true);

    expect(within(nav).queryByRole("link", { name: /Utilisateurs/ })).toBeNull();
    expect(within(nav).queryByRole("link", { name: /Journal/ })).toBeNull();
    expect(within(nav).queryByText("Administration")).toBeNull();
    expect(within(nav).getByRole("link", { name: /Produits/ })).toBeInTheDocument();
  });

  it("shows the built administrator pages, the current one marked", () => {
    const nav = renderNav("ADMIN");

    const link = within(nav).getByRole("link", { name: "Utilisateurs" });
    expect(link).toHaveAttribute("href", "/utilisateurs");
    expect(link).toHaveAttribute("aria-current", "page");
    expect(within(nav).getByRole("link", { name: "Tableau de bord" })).toHaveAttribute(
      "href",
      "/tableau-de-bord",
    );
    expect(within(nav).getByRole("link", { name: "Rapports" })).toHaveAttribute(
      "href",
      "/rapports",
    );
    expect(within(nav).getByRole("link", { name: "Journal" })).toHaveAttribute("href", "/journal");
    expect(within(nav).getByRole("link", { name: "Prévisions" })).toHaveAttribute(
      "href",
      "/previsions",
    );
    expect(within(nav).getByRole("link", { name: "Anomalies" })).toHaveAttribute(
      "href",
      "/anomalies",
    );
    expect(within(nav).getByRole("link", { name: "Paramètres" })).toHaveAttribute(
      "href",
      "/parametres",
    );
  });
});
