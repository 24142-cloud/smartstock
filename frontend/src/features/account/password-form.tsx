"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Loader2 } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { FormAlert } from "@/components/form-alert";
import { GroupedField } from "@/components/grouped-field";
import { GroupedList } from "@/components/grouped-list";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { applyApiErrors } from "@/lib/api/form-errors";
import { postBff } from "@/lib/auth/bff";

import { passwordSchema, type PasswordValues } from "./schemas";

const EMPTY: PasswordValues = { current_password: "", new_password: "", confirm: "" };

/**
 * « Mot de passe »: goes through the BFF route, which signs this session in again after
 * Django revokes every session of the user (the other devices are signed out).
 */
export function PasswordForm() {
  const [formError, setFormError] = useState<string | null>(null);
  const { register, handleSubmit, formState, setError, reset } = useForm<PasswordValues>({
    resolver: zodResolver(passwordSchema),
    defaultValues: EMPTY,
  });
  const { errors, isSubmitting } = formState;

  const submit = handleSubmit(async ({ current_password, new_password }) => {
    setFormError(null);
    try {
      await postBff("/api/auth/change-password", { current_password, new_password });
      reset(EMPTY);
      toast.success("Mot de passe modifié", {
        description: "Vos autres sessions ont été fermées.",
      });
    } catch (error) {
      setFormError(
        applyApiErrors(error, setError, {
          current_password: "current_password",
          new_password: "new_password",
        }),
      );
    }
  });

  return (
    <form
      method="post"
      onSubmit={submit}
      noValidate
      className="space-y-3"
      aria-labelledby="mot-de-passe-titre"
    >
      <h2 id="mot-de-passe-titre" className="text-headline font-bold">
        Mot de passe
      </h2>
      <FormAlert message={formError} />
      <GroupedList footer="Au moins 10 caractères, ni trop courant ni uniquement des chiffres. Vos autres sessions seront fermées.">
        <GroupedField label="Mot de passe actuel" error={errors.current_password?.message}>
          {(control) => (
            <Input
              {...control}
              {...register("current_password")}
              type="password"
              autoComplete="current-password"
            />
          )}
        </GroupedField>
        <GroupedField label="Nouveau mot de passe" error={errors.new_password?.message}>
          {(control) => (
            <Input
              {...control}
              {...register("new_password")}
              type="password"
              autoComplete="new-password"
            />
          )}
        </GroupedField>
        <GroupedField label="Confirmer le mot de passe" error={errors.confirm?.message}>
          {(control) => (
            <Input
              {...control}
              {...register("confirm")}
              type="password"
              autoComplete="new-password"
            />
          )}
        </GroupedField>
      </GroupedList>
      <div className="flex justify-end">
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting ? <Loader2 className="animate-spin" aria-hidden /> : null}
          Changer le mot de passe
        </Button>
      </div>
    </form>
  );
}
