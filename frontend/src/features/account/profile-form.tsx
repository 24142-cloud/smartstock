"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Loader2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { GroupedField } from "@/components/grouped-field";
import { GroupedList } from "@/components/grouped-list";
import { FormAlert } from "@/components/form-alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, unwrap } from "@/lib/api/client";
import { applyApiErrors } from "@/lib/api/form-errors";
import type { SessionUser } from "@/lib/auth/session";

import { profileSchema, type ProfileInput, type ProfileValues } from "./schemas";

/** « Profil »: first name, last name and phone of the signed-in user (`PATCH auth/me/`). */
export function ProfileForm({ user }: { user: SessionUser }) {
  const router = useRouter();
  const [formError, setFormError] = useState<string | null>(null);
  const { register, handleSubmit, formState, setError, reset } = useForm<
    ProfileInput,
    unknown,
    ProfileValues
  >({
    resolver: zodResolver(profileSchema),
    defaultValues: { first_name: user.first_name, last_name: user.last_name, phone: user.phone },
  });
  const { errors, isSubmitting, isDirty } = formState;

  const submit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      const updated = unwrap(await api.PATCH("/api/v1/auth/me/", { body: values }));
      reset({ first_name: updated.first_name, last_name: updated.last_name, phone: updated.phone });
      toast.success("Profil enregistré");
      // The shell shows the name: reload the server data of the layout.
      router.refresh();
    } catch (error) {
      setFormError(
        applyApiErrors(error, setError, {
          first_name: "first_name",
          last_name: "last_name",
          phone: "phone",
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
      aria-labelledby="profil-titre"
    >
      <h2 id="profil-titre" className="text-headline font-bold">
        Profil
      </h2>
      <FormAlert message={formError} />
      <GroupedList footer="Votre nom apparaît dans le journal des opérations et sur les mouvements que vous enregistrez.">
        <GroupedField label="Prénom" error={errors.first_name?.message}>
          {(control) => (
            <Input {...control} {...register("first_name")} autoComplete="given-name" />
          )}
        </GroupedField>
        <GroupedField label="Nom" error={errors.last_name?.message}>
          {(control) => (
            <Input {...control} {...register("last_name")} autoComplete="family-name" />
          )}
        </GroupedField>
        <GroupedField
          label="Téléphone"
          description="Facultatif, format +222 suivi de 8 chiffres."
          error={errors.phone?.message}
        >
          {(control) => <Input {...control} {...register("phone")} type="tel" autoComplete="tel" />}
        </GroupedField>
      </GroupedList>
      <div className="flex justify-end">
        <Button type="submit" disabled={isSubmitting || !isDirty}>
          {isSubmitting ? <Loader2 className="animate-spin" aria-hidden /> : null}
          Enregistrer le profil
        </Button>
      </div>
    </form>
  );
}
