import { z } from "zod";

import { TIME_PATTERN } from "@/components/time-field";
import { MAX_BACKDATE_DAYS } from "@/features/movements/schemas";
import { formatQuantity, fromZonedParts } from "@/lib/format";

import type { OrderCreateBody, PurchaseOrderDetail, ReceiveBody } from "./api";

/** The API's rules, checked before the call; the API checks them again. */

export const MAX_ORDER_LINES = 100;
export const MAX_LINE_QUANTITY = 1_000_000;
const FUTURE_TOLERANCE_MS = 5 * 60_000;
const DAY_MS = 24 * 60 * 60_000;

const MONEY = /^\d{1,10}([.,]\d{1,2})?$/;

/** « 450 », « 450,5 » or « 450.50 » → 450.5; `null` when it is not an amount. */
export function parseMoney(value: string): number | null {
  const trimmed = value.trim();
  return MONEY.test(trimmed) ? Number(trimmed.replace(",", ".")) : null;
}

/** The API's decimal « 410.00 » as typed in a French field: « 410,00 ». */
export const moneyInput = (value: string) => value.replace(".", ",");

const QUANTITY = /^\d+$/;

/** A line's total, or `null` while its quantity or cost is not a number yet. */
export function lineTotal(line: { quantity: string; unit_cost: string }): number | null {
  const quantity = line.quantity.trim();
  const cost = parseMoney(line.unit_cost);
  return QUANTITY.test(quantity) && cost !== null ? Number(quantity) * cost : null;
}

/** The sum of the lines that have a total. */
export const orderTotal = (lines: { quantity: string; unit_cost: string }[]) =>
  lines.reduce((sum, line) => sum + (lineTotal(line) ?? 0), 0);

export type OrderLineValues = { product: string; quantity: string; unit_cost: string };

export type OrderFormValues = {
  supplier: string;
  expected_at: string;
  notes: string;
  lines: OrderLineValues[];
};

export const emptyLine = (): OrderLineValues => ({ product: "", quantity: "", unit_cost: "" });

export const orderSchema = z
  .object({
    supplier: z.string().min(1, "Choisissez le fournisseur."),
    expected_at: z.string(),
    notes: z.string().trim(),
    lines: z
      .array(
        z.object({
          product: z.string().min(1, "Choisissez un produit."),
          quantity: z
            .string()
            .trim()
            .min(1, "Saisissez la quantité.")
            .regex(QUANTITY, "Saisissez un nombre entier.")
            .refine((value) => Number(value) >= 1, "La quantité doit être au moins 1.")
            .refine(
              (value) => Number(value) <= MAX_LINE_QUANTITY,
              `${formatQuantity(MAX_LINE_QUANTITY)} unités au maximum par ligne.`,
            ),
          unit_cost: z
            .string()
            .trim()
            .min(1, "Saisissez le coût unitaire.")
            .regex(MONEY, "Saisissez un montant, par exemple 410 ou 410,50."),
        }),
      )
      .min(1, "Ajoutez au moins une ligne.")
      .max(MAX_ORDER_LINES, `Une commande compte au plus ${MAX_ORDER_LINES} lignes.`),
  })
  .superRefine((values, context) => {
    const seen = new Map<string, number>();
    values.lines.forEach((line, index) => {
      if (!line.product) return;
      const first = seen.get(line.product);
      if (first === undefined) seen.set(line.product, index);
      else {
        context.addIssue({
          code: "custom",
          path: ["lines", index, "product"],
          message: `Ce produit figure déjà sur la commande (ligne ${first + 1}).`,
        });
      }
    });
  });

export function toOrderBody(values: OrderFormValues): OrderCreateBody {
  return {
    supplier: Number(values.supplier),
    expected_at: values.expected_at || null,
    notes: values.notes.trim(),
    lines: values.lines.map((line) => ({
      product: Number(line.product),
      quantity: Number(line.quantity),
      unit_cost: (parseMoney(line.unit_cost) ?? 0).toFixed(2),
    })),
  };
}

// ─── Reception ────────────────────────────────────────────────────────

export type ReceptionFormValues = {
  lines: { line: number; quantity: string }[];
  day: string;
  time: string;
  comment: string;
};

/** Each quantity at most what remains of its line; at least one above zero; the date
 * within the movement window and not before the order. */
export function receptionSchema(order: PurchaseOrderDetail, now: () => Date = () => new Date()) {
  const remaining = new Map(order.lines.map((line) => [line.id, line.remaining_qty]));
  return z
    .object({
      lines: z.array(z.object({ line: z.number(), quantity: z.string().trim() })),
      day: z.string().min(1, "Choisissez la date de réception."),
      time: z.string().regex(TIME_PATTERN, "Saisissez l'heure sur 24 h, par exemple 14:05."),
      comment: z.string().trim(),
    })
    .superRefine((values, context) => {
      let total = 0;
      values.lines.forEach((entry, index) => {
        const path = ["lines", index, "quantity"];
        const quantity = entry.quantity === "" ? 0 : Number(entry.quantity);
        if (!QUANTITY.test(entry.quantity || "0")) {
          context.addIssue({ code: "custom", path, message: "Saisissez un nombre entier." });
          return;
        }
        const left = remaining.get(entry.line) ?? 0;
        if (quantity > left) {
          context.addIssue({
            code: "custom",
            path,
            message: `Reste à recevoir : ${formatQuantity(left)} ${left > 1 ? "unités" : "unité"}.`,
          });
        }
        total += quantity;
      });
      if (total === 0) {
        context.addIssue({
          code: "custom",
          path: ["lines"],
          message: "Saisissez au moins une quantité à recevoir.",
        });
      }
      if (values.day && TIME_PATTERN.test(values.time)) {
        const moment = Date.parse(fromZonedParts(values.day, values.time));
        const current = now().getTime();
        if (moment > current + FUTURE_TOLERANCE_MS) {
          context.addIssue({
            code: "custom",
            path: ["day"],
            message: "La date ne peut pas être dans le futur.",
          });
        } else if (moment < current - MAX_BACKDATE_DAYS * DAY_MS) {
          context.addIssue({
            code: "custom",
            path: ["day"],
            message: `La date ne peut pas remonter à plus de ${MAX_BACKDATE_DAYS} jours.`,
          });
        } else if (moment < Math.floor(Date.parse(order.ordered_at) / 60_000) * 60_000) {
          context.addIssue({
            code: "custom",
            path: ["day"],
            message: "La réception ne peut pas précéder la date de commande.",
          });
        }
      }
    });
}

/**
 * The API body. `opened` is the date and time the form started with (« now »): left as is,
 * no `received_at` is sent and the API dates the reception itself, to the second.
 */
export function toReceiveBody(
  values: ReceptionFormValues,
  opened?: { day: string; time: string },
): ReceiveBody {
  const unchanged = opened && opened.day === values.day && opened.time === values.time;
  return {
    ...(unchanged ? {} : { received_at: fromZonedParts(values.day, values.time) }),
    comment: values.comment.trim(),
    lines: values.lines.map((entry) => ({
      line: entry.line,
      quantity: entry.quantity === "" ? 0 : Number(entry.quantity),
    })),
  };
}
