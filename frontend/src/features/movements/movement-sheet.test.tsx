import { screen, waitFor, within } from "@testing-library/react";
import userEvent, { type UserEvent } from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { API, page, PRODUCT, SUPPLIER } from "@/features/catalog/test-data";
import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import type { Movement } from "./api";
import {
  MovementSheetProvider,
  useMovementSheet,
  type MovementSheetOptions,
} from "./movement-sheet";

vi.mock("next/navigation", () => import("@/test/next-navigation"));

const OTHER = {
  ...PRODUCT,
  id: 13,
  reference: "EPI-00013",
  name: "Riz parfumé 5 kg",
  quantity: 80,
};

function movement(body: Record<string, unknown>, quantityAfter: number): Movement {
  return {
    id: 501,
    product: { id: PRODUCT.id, reference: PRODUCT.reference, name: PRODUCT.name },
    movement_type: body.movement_type as Movement["movement_type"],
    movement_type_display: "Sortie",
    reason: (body.reason as Movement["reason"]) ?? null,
    reason_display: body.reason ? "Vente" : null,
    quantity: body.quantity as number,
    quantity_after: quantityAfter,
    occurred_at: body.occurred_at as string,
    supplier: null,
    purchase_order_line: null,
    created_by: { id: 2, full_name: "Mariem Mint Ahmed" },
    comment: (body.comment as string) ?? "",
    created_at: body.occurred_at as string,
  };
}

function Opener({ options }: { options: MovementSheetOptions }) {
  const open = useMovementSheet();
  return (
    <button type="button" onClick={() => open(options)}>
      Ouvrir
    </button>
  );
}

async function openSheet(user: UserEvent, options: MovementSheetOptions = {}) {
  renderWithProviders(
    <MovementSheetProvider>
      <Opener options={options} />
    </MovementSheetProvider>,
  );
  await user.click(screen.getByRole("button", { name: "Ouvrir" }));
  return screen.findByRole("dialog", { name: "Nouveau mouvement de stock" });
}

let posted: Record<string, unknown> | null;

beforeEach(() => {
  posted = null;
  server.use(
    http.get(`${API}/products`, () => HttpResponse.json(page([PRODUCT, OTHER]))),
    http.get(`${API}/suppliers`, () => HttpResponse.json(page([SUPPLIER]))),
    http.post(`${API}/movements`, async ({ request }) => {
      posted = (await request.json()) as Record<string, unknown>;
      return HttpResponse.json(movement(posted, 12), { status: 201 });
    }),
  );
});

describe("MovementSheet", () => {
  it("shows the stock live and blocks an exit above it without calling the API", async () => {
    const user = userEvent.setup();
    const sheet = await openSheet(user, { type: "OUT", productId: PRODUCT.id });

    expect(await within(sheet).findByText("Disponible : 14")).toBeInTheDocument();
    await user.type(within(sheet).getByLabelText(/^Quantité/), "15");
    expect(within(sheet).getByText("Stock après opération : -1")).toBeInTheDocument();
    await user.click(within(sheet).getByRole("button", { name: "Enregistrer la sortie" }));

    expect(
      await within(sheet).findByText("Stock insuffisant : 14 unités disponibles."),
    ).toBeInTheDocument();
    expect(within(sheet).getByText("Choisissez le motif de la sortie.")).toBeInTheDocument();
    expect(posted).toBeNull();
  });

  it("records an exit with its reason and the date of now", async () => {
    const user = userEvent.setup();
    const sheet = await openSheet(user, { type: "OUT", productId: PRODUCT.id });

    await user.type(await within(sheet).findByLabelText(/^Quantité/), "2");
    expect(within(sheet).getByText("Stock après opération : 12")).toBeInTheDocument();
    await user.click(within(sheet).getByRole("combobox", { name: /^Motif/ }));
    await user.click(await screen.findByRole("option", { name: "Vente" }));
    await user.click(within(sheet).getByRole("button", { name: "Enregistrer la sortie" }));

    await waitFor(() => expect(posted).not.toBeNull());
    expect(posted).toMatchObject({
      product: PRODUCT.id,
      movement_type: "OUT",
      quantity: 2,
      reason: "SALE",
      comment: "",
    });
    expect(posted).not.toHaveProperty("supplier");
    const sent = Date.parse(posted?.occurred_at as string);
    expect(Math.abs(sent - Date.now())).toBeLessThan(2 * 60_000);
    expect(
      await screen.findByText("Sortie enregistrée : 2 unités. Stock restant 12."),
    ).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("puts the API's refusal on the quantity field", async () => {
    server.use(
      http.post(`${API}/movements`, () =>
        HttpResponse.json(
          {
            type: "conflict",
            detail: "Stock insuffisant : 10 unités disponibles, 12 demandées.",
            errors: { quantity: ["Stock insuffisant : 10 unités disponibles, 12 demandées."] },
          },
          { status: 409 },
        ),
      ),
    );
    const user = userEvent.setup();
    const sheet = await openSheet(user, { type: "OUT", productId: PRODUCT.id });

    await user.type(await within(sheet).findByLabelText(/^Quantité/), "12");
    await user.click(within(sheet).getByRole("combobox", { name: /^Motif/ }));
    await user.click(await screen.findByRole("option", { name: "Perte ou casse" }));
    await user.click(within(sheet).getByRole("button", { name: "Enregistrer la sortie" }));

    const message = await within(sheet).findByText(
      "Stock insuffisant : 10 unités disponibles, 12 demandées.",
    );
    expect(message).toBeInTheDocument();
    // Shown once, under the field: no duplicate banner.
    expect(within(sheet).getAllByText(/Stock insuffisant/)).toHaveLength(1);
    expect(within(sheet).getByLabelText(/^Quantité/)).toHaveAttribute("aria-invalid", "true");
  });

  it("defaults an entry's supplier to the product's main supplier", async () => {
    const user = userEvent.setup();
    const sheet = await openSheet(user, { type: "IN", productId: PRODUCT.id });

    expect(await within(sheet).findByRole("combobox", { name: /^Fournisseur/ })).toHaveTextContent(
      SUPPLIER.name,
    );
    await user.type(within(sheet).getByLabelText(/^Quantité/), "30");
    expect(within(sheet).getByText("Stock après opération : 44")).toBeInTheDocument();
    await user.click(within(sheet).getByRole("button", { name: "Enregistrer l'entrée" }));

    await waitFor(() =>
      expect(posted).toMatchObject({ movement_type: "IN", quantity: 30, supplier: SUPPLIER.id }),
    );
    expect(posted).not.toHaveProperty("reason");
  });

  it("asks a comment and a confirmation for an adjustment, then sends the signed difference", async () => {
    const user = userEvent.setup();
    const sheet = await openSheet(user, { type: "ADJUSTMENT", productId: PRODUCT.id });

    await user.type(await within(sheet).findByLabelText(/^Écart/), "-3");
    expect(within(sheet).getByText("Stock après opération : 11")).toBeInTheDocument();
    await user.click(within(sheet).getByRole("button", { name: "Enregistrer l'ajustement" }));
    expect(
      await within(sheet).findByText("Expliquez la raison de l'ajustement."),
    ).toBeInTheDocument();

    await user.type(within(sheet).getByLabelText(/^Commentaire/), "Inventaire : 3 packs abîmés");
    await user.click(within(sheet).getByRole("button", { name: "Enregistrer l'ajustement" }));
    const confirm = await screen.findByRole("alertdialog", { name: "Confirmer l'ajustement" });
    expect(confirm).toHaveTextContent("passera de 14 à 11");
    expect(posted).toBeNull();
    await user.click(within(confirm).getByRole("button", { name: "Enregistrer l'ajustement" }));

    await waitFor(() =>
      expect(posted).toMatchObject({
        movement_type: "ADJUSTMENT",
        quantity: -3,
        comment: "Inventaire : 3 packs abîmés",
      }),
    );
  });
});
