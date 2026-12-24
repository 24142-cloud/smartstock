import { z } from "zod";

import { TIME_PATTERN } from "@/components/time-field";
import { formatQuantity, fromZonedParts } from "@/lib/format";

import type { MovementBody, MovementType, OutReason } from "./api";

/** A movement may be entered late, at most this many days back (decision 2026-12-22). */
export const MAX_BACKDATE_DAYS = 7;
/** Clock difference tolerated between the browser and the server. */
const FUTURE_TOLERANCE_MS = 5 * 60_000;
const MAX_QUANTITY = 1_000_000;

export type MovementFormValues = {
  movement_type: MovementType;
  product: string;
  /** Units for an entry or an exit; a signed difference (« -3 », « +5 ») for an adjustment. */
  quantity: string;
  reason: OutReason | "";
  supplier: string;
  /** Calendar day and time in the business time zone. */
  day: string;
  time: string;
  comment: string;
};

/** The signed change of stock the form describes (`null` while the quantity is invalid). */
export function deltaOf(values: Pick<MovementFormValues, "movement_type" | "quantity">) {
  const text = values.quantity.trim().replace(/^\+/, "");
  const pattern = values.movement_type === "ADJUSTMENT" ? /^-?\d+$/ : /^\d+$/;
  if (!pattern.test(text)) return null;
  const quantity = Number(text);
  return values.movement_type === "OUT" ? -quantity : quantity;
}

function units(count: number) {
  return `${formatQuantity(count)} ${count > 1 ? "unités" : "unité"}`;
}

function quantityError(type: MovementType, text: string): string | null {
  if (!text.trim()) return type === "ADJUSTMENT" ? "Saisissez l'écart." : "Saisissez une quantité.";
  const delta = deltaOf({ movement_type: type, quantity: text });
  if (delta === null) {
    return type === "ADJUSTMENT"
      ? "Saisissez un nombre entier, par exemple -3 ou 5."
      : "Saisissez un nombre entier d'unités, sans signe ni décimale.";
  }
  if (Math.abs(delta) > MAX_QUANTITY) return "La quantité ne peut pas dépasser 1 000 000 unités.";
  if (type === "ADJUSTMENT" && delta === 0) {
    return "Un ajustement doit modifier le stock (différent de 0).";
  }
  if (type !== "ADJUSTMENT" && delta === 0) return "La quantité doit être au moins 1.";
  return null;
}

/**
 * The API's rules (`MovementCreate`), checked before the call. `available` is the
 * product's current stock, so taking more than it holds is blocked here too (the API
 * checks again, under the row lock).
 */
export function movementSchema(available: number | undefined, now: () => Date = () => new Date()) {
  return z
    .object({
      movement_type: z.enum(["IN", "OUT", "ADJUSTMENT"]),
      product: z.string().min(1, "Choisissez un produit."),
      quantity: z.string(),
      reason: z.enum(["", "SALE", "INTERNAL_USE", "LOSS", "RETURN_TO_SUPPLIER"]),
      supplier: z.string(),
      day: z.string().min(1, "Choisissez la date de l'opération."),
      time: z.string().regex(TIME_PATTERN, "Saisissez l'heure sur 24 h, par exemple 14:05."),
      comment: z.string().trim().max(1000, "1 000 caractères au maximum."),
    })
    .superRefine((values, context) => {
      const issue = (path: keyof MovementFormValues, message: string) =>
        context.addIssue({ code: "custom", path: [path], message });

      const invalid = quantityError(values.movement_type, values.quantity);
      if (invalid) issue("quantity", invalid);
      const delta = deltaOf(values);
      if (!invalid && delta !== null && available !== undefined && available + delta < 0) {
        issue(
          "quantity",
          `Stock insuffisant : ${units(available)} ${available > 1 ? "disponibles" : "disponible"}.`,
        );
      }
      if (values.movement_type === "OUT" && !values.reason) {
        issue("reason", "Choisissez le motif de la sortie.");
      }
      if (values.movement_type === "ADJUSTMENT" && !values.comment) {
        issue("comment", "Expliquez la raison de l'ajustement.");
      }
      if (values.day && TIME_PATTERN.test(values.time)) {
        const moment = Date.parse(fromZonedParts(values.day, values.time));
        const current = now().getTime();
        if (moment > current + FUTURE_TOLERANCE_MS) {
          issue("day", "La date ne peut pas être dans le futur.");
        } else if (moment < current - MAX_BACKDATE_DAYS * 24 * 3600_000) {
          issue("day", "La date ne peut pas remonter à plus de 7 jours.");
        }
      }
    });
}

/** The form values as the API's request body. */
export function toMovementBody(values: MovementFormValues): MovementBody {
  const delta = deltaOf(values) ?? 0;
  const body: MovementBody = {
    product: Number(values.product),
    movement_type: values.movement_type,
    quantity: values.movement_type === "ADJUSTMENT" ? delta : Math.abs(delta),
    occurred_at: fromZonedParts(values.day, values.time),
    comment: values.comment.trim(),
  };
  if (values.movement_type === "OUT") body.reason = values.reason as OutReason;
  if (values.movement_type === "IN" && values.supplier) body.supplier = Number(values.supplier);
  return body;
}
