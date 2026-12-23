import { z } from "zod";

import { phoneSchema } from "@/features/account/schemas";

/** The API's rules, checked before the call; the API checks them again. */

const required = (message: string, max: number) =>
  z.string().trim().min(1, message).max(max, `${max} caractères au maximum.`);

/** « 450 », « 450,5 » or « 450.50 » → "450.50" (the API's decimal string). */
const price = z
  .string()
  .trim()
  .min(1, "Saisissez le prix unitaire.")
  .regex(/^\d{1,10}([.,]\d{1,2})?$/, "Saisissez un prix, par exemple 450 ou 450,50.")
  .transform((value) => Number(value.replace(",", ".")).toFixed(2));

const wholeNumber = (missing: string) =>
  z
    .string()
    .trim()
    .min(1, missing)
    .regex(/^\d+$/, "Saisissez un nombre entier, sans signe ni décimale.")
    .transform(Number);

/** Days, 1 to 365; empty is allowed here (optional for a product). */
const leadTime = z
  .string()
  .trim()
  .regex(/^\d*$/, "Saisissez un nombre de jours.")
  .refine((value) => value === "" || (Number(value) >= 1 && Number(value) <= 365), {
    message: "Le délai doit être compris entre 1 et 365 jours.",
  });

const pick = (message: string) => z.string().min(1, message).transform(Number);

export const productSchema = z.object({
  name: required("Saisissez le nom du produit.", 200),
  reference: required("Saisissez la référence.", 50).transform((value) => value.toUpperCase()),
  description: z.string().trim(),
  category: pick("Choisissez une catégorie."),
  supplier: pick("Choisissez un fournisseur."),
  unit_price: price,
  min_threshold: wholeNumber("Saisissez le seuil minimal (0 si aucun)."),
  lead_time_days: leadTime.transform((value) => (value === "" ? null : Number(value))),
});

export const supplierSchema = z.object({
  name: required("Saisissez la raison sociale.", 200),
  contact_person: z.string().trim().max(150, "150 caractères au maximum."),
  phone: phoneSchema,
  email: z
    .string()
    .trim()
    .refine((value) => value === "" || z.email().safeParse(value).success, {
      message: "Adresse email invalide.",
    }),
  address: z.string().trim(),
  lead_time_days: leadTime
    .refine((value) => value !== "", { message: "Saisissez le délai de livraison." })
    .transform(Number),
});

export const categorySchema = z.object({
  name: required("Saisissez le nom de la catégorie.", 100),
  description: z.string().trim(),
});

export type ProductInput = z.input<typeof productSchema>;
export type ProductValues = z.output<typeof productSchema>;
export type SupplierInput = z.input<typeof supplierSchema>;
export type SupplierValues = z.output<typeof supplierSchema>;
export type CategoryValues = z.infer<typeof categorySchema>;
