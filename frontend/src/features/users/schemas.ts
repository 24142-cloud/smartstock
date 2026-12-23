import { z } from "zod";

import { newPasswordSchema, phoneSchema } from "@/features/account/schemas";

export const ROLE_OPTIONS = [
  {
    value: "MANAGER",
    label: "Gestionnaire de stock",
    description:
      "Enregistre les mouvements et les commandes, consulte le catalogue et les analyses.",
  },
  {
    value: "ADMIN",
    label: "Administrateur",
    description:
      "Tout ce que fait un gestionnaire, plus le catalogue, les utilisateurs, les paramètres et le lancement des analyses.",
  },
] as const;

const identity = {
  first_name: z
    .string()
    .trim()
    .min(1, "Saisissez le prénom.")
    .max(150, "150 caractères au maximum."),
  last_name: z.string().trim().min(1, "Saisissez le nom.").max(150, "150 caractères au maximum."),
  phone: phoneSchema,
  role: z.enum(["ADMIN", "MANAGER"], { error: "Choisissez un rôle." }),
};

export const createUserSchema = z.object({
  ...identity,
  email: z
    .string()
    .trim()
    .min(1, "Saisissez l'adresse email.")
    .pipe(z.email("Adresse email invalide.")),
  password: newPasswordSchema,
});

export const editUserSchema = z.object(identity);

export const setPasswordSchema = z
  .object({ new_password: newPasswordSchema, confirm: z.string() })
  .refine((values) => values.new_password === values.confirm, {
    path: ["confirm"],
    message: "Les deux mots de passe ne correspondent pas.",
  });

export type CreateUserInput = z.input<typeof createUserSchema>;
export type CreateUserValues = z.output<typeof createUserSchema>;
export type EditUserInput = z.input<typeof editUserSchema>;
export type EditUserValues = z.output<typeof editUserSchema>;
export type SetPasswordValues = z.infer<typeof setPasswordSchema>;
