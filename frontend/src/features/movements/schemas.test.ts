import { describe, expect, it } from "vitest";

import { deltaOf, movementSchema, toMovementBody, type MovementFormValues } from "./schemas";

// 22/12/2026 14:00 in Nouakchott (UTC+0).
const NOW = new Date("2026-12-22T14:00:00Z");
const now = () => NOW;

const VALID: MovementFormValues = {
  movement_type: "OUT",
  product: "12",
  quantity: "8",
  reason: "SALE",
  supplier: "",
  day: "2026-12-22",
  time: "13:30",
  comment: "",
};

function errors(values: Partial<MovementFormValues>, available?: number) {
  const result = movementSchema(available, now).safeParse({ ...VALID, ...values });
  return result.success
    ? {}
    : Object.fromEntries(result.error.issues.map((issue) => [issue.path[0], issue.message]));
}

describe("movementSchema", () => {
  it("accepts a valid exit within the stock", () => {
    expect(errors({}, 42)).toEqual({});
    expect(errors({ quantity: "42" }, 42)).toEqual({});
  });

  it("blocks an exit or a negative adjustment above the stock", () => {
    expect(errors({ quantity: "43" }, 42)).toEqual({
      quantity: "Stock insuffisant : 42 unités disponibles.",
    });
    expect(errors({ quantity: "2" }, 1)).toEqual({
      quantity: "Stock insuffisant : 1 unité disponible.",
    });
    expect(
      errors({ movement_type: "ADJUSTMENT", quantity: "-5", reason: "", comment: "Casse" }, 4),
    ).toEqual({ quantity: "Stock insuffisant : 4 unités disponibles." });
  });

  it("checks the quantity by type", () => {
    expect(errors({ quantity: "" })).toEqual({ quantity: "Saisissez une quantité." });
    expect(errors({ quantity: "0" })).toEqual({ quantity: "La quantité doit être au moins 1." });
    expect(errors({ quantity: "-2" }).quantity).toMatch(/sans signe/);
    expect(errors({ quantity: "2,5" }).quantity).toMatch(/sans signe/);
    expect(
      errors({ movement_type: "ADJUSTMENT", quantity: "0", reason: "", comment: "Inventaire" }),
    ).toEqual({ quantity: "Un ajustement doit modifier le stock (différent de 0)." });
  });

  it("requires a reason for an exit and a comment for an adjustment", () => {
    expect(errors({ reason: "" })).toEqual({ reason: "Choisissez le motif de la sortie." });
    expect(
      errors({ movement_type: "ADJUSTMENT", quantity: "3", reason: "", comment: "  " }),
    ).toEqual({ comment: "Expliquez la raison de l'ajustement." });
  });

  it("allows 7 days back and 5 minutes ahead, nothing more", () => {
    expect(errors({ day: "2026-12-22", time: "14:04" })).toEqual({});
    expect(errors({ day: "2026-12-22", time: "14:06" })).toEqual({
      day: "La date ne peut pas être dans le futur.",
    });
    expect(errors({ day: "2026-12-15", time: "14:01" })).toEqual({});
    expect(errors({ day: "2026-12-15", time: "13:59" })).toEqual({
      day: "La date ne peut pas remonter à plus de 7 jours.",
    });
    const badTime = { time: "Saisissez l'heure sur 24 h, par exemple 14:05." };
    expect(errors({ time: "1430" })).toEqual(badTime);
    expect(errors({ time: "25:10" })).toEqual(badTime);
  });
});

describe("toMovementBody", () => {
  it("sends only the fields of the movement type", () => {
    expect(toMovementBody(VALID)).toEqual({
      product: 12,
      movement_type: "OUT",
      quantity: 8,
      reason: "SALE",
      occurred_at: "2026-12-22T13:30:00.000Z",
      comment: "",
    });
    expect(toMovementBody({ ...VALID, movement_type: "IN", reason: "", supplier: "3" })).toEqual({
      product: 12,
      movement_type: "IN",
      quantity: 8,
      supplier: 3,
      occurred_at: "2026-12-22T13:30:00.000Z",
      comment: "",
    });
  });

  it("sends an adjustment as a signed difference", () => {
    const adjustment = { ...VALID, movement_type: "ADJUSTMENT" as const, reason: "" as const };
    expect(toMovementBody({ ...adjustment, quantity: "-3", comment: " Casse " })).toMatchObject({
      quantity: -3,
      comment: "Casse",
    });
    expect(toMovementBody({ ...adjustment, quantity: "+5" }).quantity).toBe(5);
    expect(deltaOf({ movement_type: "OUT", quantity: "8" })).toBe(-8);
    expect(deltaOf({ movement_type: "IN", quantity: "abc" })).toBeNull();
  });
});
