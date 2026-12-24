import { describe, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api/client";

import { applyLineErrors } from "./form-errors";

describe("applyLineErrors", () => {
  it("puts positional line errors on their fields", () => {
    const setError = vi.fn();
    const error = new ApiError(400, {
      type: "validation_error",
      detail: "Certaines informations sont invalides.",
      errors: {
        lines: { "1": { product: ["Ce produit n'est pas fourni par Sahel Distribution."] } },
      },
    });

    expect(applyLineErrors(error, setError, { notes: "notes" })).toBeNull();
    expect(setError).toHaveBeenCalledWith(
      "lines.1.product",
      { type: "server", message: "Ce produit n'est pas fourni par Sahel Distribution." },
      { shouldFocus: true },
    );
  });

  it("shows a message about the whole list, or a conflict, in the banner", () => {
    const setError = vi.fn();
    const list = new ApiError(400, {
      detail: "Certaines informations sont invalides.",
      errors: { lines: ["Saisissez au moins une quantité à recevoir."] },
    });
    expect(applyLineErrors(list, setError, {})).toBe("Saisissez au moins une quantité à recevoir.");

    const conflict = new ApiError(409, {
      detail: "Cette commande est déjà réceptionnée ou annulée.",
    });
    expect(applyLineErrors(conflict, setError, {})).toBe(
      "Cette commande est déjà réceptionnée ou annulée.",
    );
    expect(setError).not.toHaveBeenCalled();
  });
});
