"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { FormAlert } from "@/components/form-alert";
import { FormField } from "@/components/form-field";
import { FormFooter, FormSection, useSubmitError } from "@/components/form-page";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";

import { useCreateSupplier, useUpdateSupplier, type Supplier } from "./api";
import { supplierSchema, type SupplierInput, type SupplierValues } from "./schemas";

const FIELDS = {
  name: "name",
  contact_person: "contact_person",
  phone: "phone",
  email: "email",
  address: "address",
  lead_time_days: "lead_time_days",
} as const;

/** « Nouveau fournisseur » / « Modifier le fournisseur »: identity, contact, delivery. */
export function SupplierForm({ supplier }: { supplier?: Supplier }) {
  const router = useRouter();
  const create = useCreateSupplier();
  const update = useUpdateSupplier();
  const { register, handleSubmit, formState, setError } = useForm<
    SupplierInput,
    unknown,
    SupplierValues
  >({
    resolver: zodResolver(supplierSchema),
    defaultValues: {
      name: supplier?.name ?? "",
      contact_person: supplier?.contact_person ?? "",
      phone: supplier?.phone ?? "",
      email: supplier?.email ?? "",
      address: supplier?.address ?? "",
      lead_time_days: String(supplier?.lead_time_days ?? 7),
    },
  });
  const { errors, isSubmitting } = formState;
  const { formError, clear, fail } = useSubmitError(setError, FIELDS);

  const submit = handleSubmit(async (values) => {
    clear();
    try {
      const saved = supplier
        ? await update.mutateAsync({ id: supplier.id, body: values })
        : await create.mutateAsync(values);
      toast.success(supplier ? "Fournisseur enregistré" : "Fournisseur créé", {
        description: saved.name,
      });
      router.push(`/fournisseurs/${saved.id}`);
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
          description="La raison sociale apparaît sur les produits et les commandes."
        >
          <FormField
            label="Raison sociale"
            required
            className="md:col-span-2"
            error={errors.name?.message}
          >
            {(c) => <Input {...c} {...register("name")} autoComplete="off" />}
          </FormField>
          <FormField label="Adresse" className="md:col-span-2" error={errors.address?.message}>
            {(c) => <Textarea {...c} {...register("address")} rows={2} />}
          </FormField>
        </FormSection>
        <FormSection title="Contact" description="La personne à appeler pour passer commande.">
          <FormField label="Personne à contacter" error={errors.contact_person?.message}>
            {(c) => <Input {...c} {...register("contact_person")} autoComplete="off" />}
          </FormField>
          <FormField
            label="Téléphone"
            description="Facultatif, +222 suivi de 8 chiffres."
            error={errors.phone?.message}
          >
            {(c) => <Input {...c} {...register("phone")} type="tel" />}
          </FormField>
          <FormField label="Adresse email" error={errors.email?.message}>
            {(c) => <Input {...c} {...register("email")} type="email" autoComplete="off" />}
          </FormField>
        </FormSection>
        <FormSection
          title="Livraison"
          description="Le délai annoncé sert tant que l'historique des commandes ne permet pas de le mesurer."
        >
          <FormField
            label="Délai de livraison"
            required
            description="En jours, entre la commande et la réception (1 à 365)."
            error={errors.lead_time_days?.message}
          >
            {(c) => <Input {...c} {...register("lead_time_days")} inputMode="numeric" />}
          </FormField>
        </FormSection>
      </div>
      <FormFooter
        cancelHref={supplier ? `/fournisseurs/${supplier.id}` : "/fournisseurs"}
        pending={isSubmitting}
        submitLabel={supplier ? "Enregistrer" : "Créer le fournisseur"}
      />
    </form>
  );
}
