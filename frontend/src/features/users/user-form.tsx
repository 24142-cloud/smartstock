"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Loader2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import {
  Controller,
  useForm,
  type FieldValues,
  type Path,
  type UseFormSetError,
} from "react-hook-form";
import { toast } from "sonner";

import { FormAlert } from "@/components/form-alert";
import { FormField } from "@/components/form-field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { applyApiErrors } from "@/lib/api/form-errors";
import { cn } from "@/lib/utils";

import { useCreateUser, useUpdateUser, type User } from "./api";
import {
  createUserSchema,
  editUserSchema,
  ROLE_OPTIONS,
  type CreateUserInput,
  type CreateUserValues,
  type EditUserInput,
  type EditUserValues,
} from "./schemas";

const LIST_PATH = "/utilisateurs";

/** A titled form section: title and help on the left, fields on the right (two columns). */
function FormSection({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: React.ReactNode;
}) {
  return (
    <section className="grid gap-6 border-b border-border p-6 last:border-b-0 lg:grid-cols-[16rem_1fr]">
      <div className="space-y-1">
        <h2 className="text-headline font-bold">{title}</h2>
        <p className="text-sm text-muted-foreground">{description}</p>
      </div>
      <div className="grid content-start gap-5 md:grid-cols-2">{children}</div>
    </section>
  );
}

/** Sticky footer « Annuler » / « Enregistrer » at the bottom of a form page. */
function FormFooter({ pending, submitLabel }: { pending: boolean; submitLabel: string }) {
  return (
    <div className="material sticky bottom-0 z-10 -mx-4 flex justify-end gap-2 border-t border-border bg-material px-4 py-3 md:-mx-8 md:px-8">
      <Button variant="outline" asChild>
        <Link href={LIST_PATH}>Annuler</Link>
      </Button>
      <Button type="submit" disabled={pending}>
        {pending ? <Loader2 className="animate-spin" aria-hidden /> : null}
        {submitLabel}
      </Button>
    </div>
  );
}

/** The role as two option cards, each saying what the role may do. */
function RoleField({
  value,
  onChange,
  error,
}: {
  value: string;
  onChange: (value: string) => void;
  error?: string;
}) {
  return (
    <fieldset
      className="space-y-2 md:col-span-2"
      aria-describedby={error ? "role-error" : undefined}
    >
      <legend className="mb-2 text-sm font-medium">
        Rôle{" "}
        <span aria-hidden className="text-muted-foreground">
          *
        </span>
      </legend>
      <RadioGroup
        value={value}
        onValueChange={onChange}
        className="grid gap-3 md:grid-cols-2"
        aria-invalid={error ? true : undefined}
      >
        {ROLE_OPTIONS.map((option) => (
          <label
            key={option.value}
            htmlFor={`role-${option.value}`}
            className={cn(
              "flex cursor-pointer items-start gap-3 rounded-lg border border-input p-4 transition-colors duration-200",
              value === option.value && "border-primary bg-muted",
            )}
          >
            <RadioGroupItem id={`role-${option.value}`} value={option.value} className="mt-0.5" />
            <span className="space-y-1">
              <span className="block text-sm font-medium">{option.label}</span>
              <span className="block text-xs text-muted-foreground">{option.description}</span>
            </span>
          </label>
        ))}
      </RadioGroup>
      {error ? (
        <p id="role-error" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}
    </fieldset>
  );
}

function useSubmitError<T extends FieldValues>(
  setError: UseFormSetError<T>,
  fields: Partial<Record<string, Path<T>>>,
) {
  const [formError, setFormError] = useState<string | null>(null);
  const fail = (error: unknown) => setFormError(applyApiErrors(error, setError, fields));
  return { formError, clear: () => setFormError(null), fail };
}

/** « Nouvel utilisateur »: identity, role and initial password. */
export function CreateUserForm() {
  const router = useRouter();
  const create = useCreateUser();
  const { register, control, handleSubmit, formState, setError } = useForm<
    CreateUserInput,
    unknown,
    CreateUserValues
  >({
    resolver: zodResolver(createUserSchema),
    defaultValues: {
      email: "",
      first_name: "",
      last_name: "",
      phone: "",
      role: "MANAGER",
      password: "",
    },
  });
  const { errors, isSubmitting } = formState;
  const { formError, clear, fail } = useSubmitError(setError, {
    email: "email",
    first_name: "first_name",
    last_name: "last_name",
    phone: "phone",
    role: "role",
    password: "password",
  });

  const submit = handleSubmit(async (values) => {
    clear();
    try {
      const user = await create.mutateAsync(values);
      toast.success("Utilisateur créé", {
        description: `${user.full_name} · ${user.role_display}`,
      });
      router.push(LIST_PATH);
    } catch (error) {
      fail(error);
    }
  });

  return (
    <form method="post" onSubmit={submit} noValidate className="flex flex-col gap-4">
      <FormAlert message={formError} />
      <div className="rounded-xl bg-card shadow-card">
        <FormSection
          title="Identité"
          description="Le nom apparaît dans le journal et sur les mouvements enregistrés."
        >
          <FormField label="Prénom" required error={errors.first_name?.message}>
            {(c) => <Input {...c} {...register("first_name")} autoComplete="off" />}
          </FormField>
          <FormField label="Nom" required error={errors.last_name?.message}>
            {(c) => <Input {...c} {...register("last_name")} autoComplete="off" />}
          </FormField>
          <FormField
            label="Adresse email"
            required
            description="Sert d'identifiant de connexion."
            error={errors.email?.message}
          >
            {(c) => <Input {...c} {...register("email")} type="email" autoComplete="off" />}
          </FormField>
          <FormField
            label="Téléphone"
            description="Facultatif, +222 suivi de 8 chiffres."
            error={errors.phone?.message}
          >
            {(c) => <Input {...c} {...register("phone")} type="tel" />}
          </FormField>
        </FormSection>
        <FormSection
          title="Accès"
          description="Le rôle décide des pages et des actions autorisées."
        >
          <Controller
            control={control}
            name="role"
            render={({ field }) => (
              <RoleField
                value={field.value}
                onChange={field.onChange}
                error={errors.role?.message}
              />
            )}
          />
          <FormField
            label="Mot de passe initial"
            required
            description="Au moins 10 caractères. Communiquez-le à la personne, qui pourra le changer dans Mon compte."
            error={errors.password?.message}
          >
            {(c) => (
              <Input {...c} {...register("password")} type="password" autoComplete="new-password" />
            )}
          </FormField>
        </FormSection>
      </div>
      <FormFooter pending={isSubmitting} submitLabel="Créer l'utilisateur" />
    </form>
  );
}

/** « Modifier l'utilisateur »: identity and role (status and password are row actions). */
export function EditUserForm({ user }: { user: User }) {
  const router = useRouter();
  const update = useUpdateUser();
  const { register, control, handleSubmit, formState, setError } = useForm<
    EditUserInput,
    unknown,
    EditUserValues
  >({
    resolver: zodResolver(editUserSchema),
    defaultValues: {
      first_name: user.first_name,
      last_name: user.last_name,
      phone: user.phone,
      role: user.role,
    },
  });
  const { errors, isSubmitting } = formState;
  const { formError, clear, fail } = useSubmitError(setError, {
    first_name: "first_name",
    last_name: "last_name",
    phone: "phone",
    role: "role",
  });

  const submit = handleSubmit(async (values) => {
    clear();
    try {
      const saved = await update.mutateAsync({ id: user.id, body: values });
      toast.success("Utilisateur enregistré", { description: saved.full_name });
      router.push(LIST_PATH);
      router.refresh();
    } catch (error) {
      fail(error);
    }
  });

  return (
    <form method="post" onSubmit={submit} noValidate className="flex flex-col gap-4">
      <FormAlert message={formError} />
      <div className="rounded-xl bg-card shadow-card">
        <FormSection
          title="Identité"
          description="Le nom apparaît dans le journal et sur les mouvements enregistrés."
        >
          <FormField label="Prénom" required error={errors.first_name?.message}>
            {(c) => <Input {...c} {...register("first_name")} autoComplete="off" />}
          </FormField>
          <FormField label="Nom" required error={errors.last_name?.message}>
            {(c) => <Input {...c} {...register("last_name")} autoComplete="off" />}
          </FormField>
          <FormField label="Adresse email" description="Identifiant de connexion, non modifiable.">
            {(c) => <Input {...c} value={user.email} readOnly disabled />}
          </FormField>
          <FormField
            label="Téléphone"
            description="Facultatif, +222 suivi de 8 chiffres."
            error={errors.phone?.message}
          >
            {(c) => <Input {...c} {...register("phone")} type="tel" />}
          </FormField>
        </FormSection>
        <FormSection
          title="Accès"
          description="Changer le rôle ferme les sessions ouvertes de la personne : elle se reconnecte avec ses nouveaux droits."
        >
          <Controller
            control={control}
            name="role"
            render={({ field }) => (
              <RoleField
                value={field.value}
                onChange={field.onChange}
                error={errors.role?.message}
              />
            )}
          />
        </FormSection>
      </div>
      <FormFooter pending={isSubmitting} submitLabel="Enregistrer" />
    </form>
  );
}
