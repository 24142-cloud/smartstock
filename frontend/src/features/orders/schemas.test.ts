import { describe, expect, it } from "vitest";

import { ORDER } from "./test-data";
import {
  lineTotal,
  orderSchema,
  orderTotal,
  parseMoney,
  receptionSchema,
  toOrderBody,
  toReceiveBody,
  type OrderFormValues,
  type ReceptionFormValues,
} from "./schemas";

/** The first message per field: the one the form shows (as zodResolver does). */
function firstIssues(list: { path: PropertyKey[]; message: string }[]) {
  const found: Record<string, string> = {};
  for (const issue of list) found[issue.path.join(".")] ??= issue.message;
  return found;
}

const VALID: OrderFormValues = {
  supplier: "3",
  expected_at: "",
  notes: " Livraison au dépôt ",
  lines: [
    { product: "12", quantity: "200", unit_cost: "180" },
    { product: "15", quantity: "60", unit_cost: "405,5" },
  ],
};

function issues(values: OrderFormValues) {
  const result = orderSchema.safeParse(values);
  return result.success ? {} : firstIssues(result.error.issues);
}

describe("orderSchema", () => {
  it("accepts a valid order and builds the API body", () => {
    expect(issues(VALID)).toEqual({});
    expect(toOrderBody(VALID)).toEqual({
      supplier: 3,
      expected_at: null,
      notes: "Livraison au dépôt",
      lines: [
        { product: 12, quantity: 200, unit_cost: "180.00" },
        { product: 15, quantity: 60, unit_cost: "405.50" },
      ],
    });
  });

  it("points at the line at fault", () => {
    const lines = [
      { product: "12", quantity: "0", unit_cost: "180" },
      { product: "12", quantity: "2", unit_cost: "1,234" },
      { product: "", quantity: "", unit_cost: "" },
    ];
    expect(issues({ ...VALID, lines })).toEqual({
      "lines.0.quantity": "La quantité doit être au moins 1.",
      "lines.1.product": "Ce produit figure déjà sur la commande (ligne 1).",
      "lines.1.unit_cost": "Saisissez un montant, par exemple 410 ou 410,50.",
      "lines.2.product": "Choisissez un produit.",
      "lines.2.quantity": "Saisissez la quantité.",
      "lines.2.unit_cost": "Saisissez le coût unitaire.",
    });
    expect(issues({ ...VALID, supplier: "", lines: [] })).toEqual({
      supplier: "Choisissez le fournisseur.",
      lines: "Ajoutez au moins une ligne.",
    });
  });

  it("computes line and order totals from what is typed", () => {
    expect(parseMoney("405,5")).toBe(405.5);
    expect(parseMoney("4,05,5")).toBeNull();
    expect(lineTotal({ quantity: "60", unit_cost: "405,5" })).toBe(24330);
    expect(lineTotal({ quantity: "", unit_cost: "405" })).toBeNull();
    expect(orderTotal([...VALID.lines, { quantity: "x", unit_cost: "1" }])).toBe(60330);
  });
});

describe("receptionSchema", () => {
  const now = () => new Date("2026-12-24T10:00:00Z");
  const values = (overrides: Partial<ReceptionFormValues> = {}): ReceptionFormValues => ({
    lines: [
      { line: 901, quantity: "80" },
      { line: 902, quantity: "0" },
    ],
    day: "2026-12-24",
    time: "09:30",
    comment: "",
    ...overrides,
  });
  function errors(input: ReceptionFormValues) {
    const result = receptionSchema(ORDER, now).safeParse(input);
    return result.success ? {} : firstIssues(result.error.issues);
  }

  it("allows a partial reception and builds the API body", () => {
    expect(errors(values())).toEqual({});
    expect(toReceiveBody(values({ comment: " Camion " }))).toEqual({
      received_at: "2026-12-24T09:30:00.000Z",
      comment: "Camion",
      lines: [
        { line: 901, quantity: 80 },
        { line: 902, quantity: 0 },
      ],
    });
  });

  it("refuses more than remains, nothing at all, and dates out of range", () => {
    expect(errors(values({ lines: [{ line: 901, quantity: "81" }] }))).toEqual({
      "lines.0.quantity": "Reste à recevoir : 80 unités.",
    });
    expect(errors(values({ lines: [{ line: 901, quantity: "" }] }))).toEqual({
      lines: "Saisissez au moins une quantité à recevoir.",
    });
    expect(errors(values({ time: "10:30" }))).toEqual({
      day: "La date ne peut pas être dans le futur.",
    });
    expect(errors(values({ day: "2026-12-19" }))).toEqual({
      day: "La réception ne peut pas précéder la date de commande.",
    });
  });
});
