import { z } from "zod";

/** Mauritanian numbers, as the API checks them: +222 then 8 digits (spaces allowed here). */
export const PHONE_PATTERN = /^\+222\d{8}$/;

/** Removes the spaces people type in phone numbers (« +222 36 00 00 01 »). */
export function normalizePhone(value: string): string {
  return value.replace(/\s+/g, "");
}

export const phoneSchema = z
  .string()
  .transform(normalizePhone)
  .refine((value) => value === "" || PHONE_PATTERN.test(value), {
    message: "Saisissez un numéro au format +222 suivi de 8 chiffres.",
  });

export const profileSchema = z.object({
  first_name: z
    .string()
    .trim()
    .min(1, "Saisissez votre prénom.")
    .max(150, "150 caractères au maximum."),
  last_name: z
    .string()
    .trim()
    .min(1, "Saisissez votre nom.")
    .max(150, "150 caractères au maximum."),
  phone: phoneSchema,
});

/** Same minimum as Django's validators (10 characters); the API checks the other rules. */
export const newPasswordSchema = z
  .string()
  .min(10, "Le mot de passe doit contenir au moins 10 caractères.");

export const passwordSchema = z
  .object({
    current_password: z.string().min(1, "Saisissez votre mot de passe actuel."),
    new_password: newPasswordSchema,
    confirm: z.string().min(1, "Confirmez le nouveau mot de passe."),
  })
  .refine((values) => values.new_password === values.confirm, {
    path: ["confirm"],
    message: "Les deux mots de passe ne correspondent pas.",
  });

export type ProfileInput = z.input<typeof profileSchema>;
export type ProfileValues = z.output<typeof profileSchema>;
export type PasswordValues = z.infer<typeof passwordSchema>;
