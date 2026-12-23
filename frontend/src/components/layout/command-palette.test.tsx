import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { router } from "@/test/next-navigation";
import { renderWithProviders } from "@/test/render";

import { CommandPalette } from "./command-palette";

vi.mock("next/navigation", () => import("@/test/next-navigation"));

describe("CommandPalette", () => {
  it("passes the typed text on and opens the product chosen", async () => {
    const onSearchChange = vi.fn();
    const onOpenChange = vi.fn();
    const user = userEvent.setup();
    renderWithProviders(
      <CommandPalette
        open
        onOpenChange={onOpenChange}
        role="MANAGER"
        actions={[]}
        onSearchChange={onSearchChange}
        products={[
          { id: "12", name: "Eau minérale 1,5 L", reference: "BOI-00012", meta: "14 en stock" },
        ]}
      />,
    );

    await user.type(screen.getByRole("combobox"), "boi-00012");
    expect(onSearchChange).toHaveBeenLastCalledWith("boi-00012");

    await user.click(screen.getByRole("option", { name: /Eau minérale 1,5 L/ }));
    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(router.push).toHaveBeenCalledWith("/produits/12");
  });

  it("lists the catalog pages of the role, not the administration", () => {
    renderWithProviders(
      <CommandPalette open onOpenChange={vi.fn()} role="MANAGER" actions={[]} products={[]} />,
    );

    expect(screen.getByRole("option", { name: /Produits/ })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: /Fournisseurs/ })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: /Utilisateurs/ })).toBeNull();
  });
});
