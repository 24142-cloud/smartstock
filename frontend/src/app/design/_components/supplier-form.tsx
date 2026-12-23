"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Loader2 } from "lucide-react";
import { Controller, useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { Combobox } from "@/components/combobox";
import { DatePicker } from "@/components/date-picker";
import { FormField } from "@/components/form-field";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";

import { CATEGORIES } from "../_data/sample";

const schema = z.object({
  name: z.string().trim().min(2, "Le nom doit contenir au moins 2 caractères."),
  phone: z
    .string()
    .trim()
    .regex(/^\+222 ?\d{2} ?\d{2} ?\d{2} ?\d{2}$/, "Format attendu : +222 45 25 18 40."),
  email: z.union([z.literal(""), z.email("Adresse email invalide.")]),
  leadTimeDays: z
    .number({ error: "Saisissez un nombre de jours." })
    .int("Nombre entier de jours.")
    .min(1, "Au moins 1 jour.")
    .max(120, "120 jours au maximum."),
  category: z.string({ error: "Choisissez une catégorie." }).min(1, "Choisissez une catégorie."),
  city: z.string({ error: "Choisissez une ville." }).min(1, "Choisissez une ville."),
  contractStart: z.date({ error: "Choisissez une date." }),
  paymentTerms: z.enum(["CASH", "30", "60"]),
  isActive: z.boolean(),
  acceptsPartial: z.boolean(),
  notes: z.string().max(500, "500 caractères au maximum."),
});

type SupplierForm = z.infer<typeof schema>;

const CITIES = ["Nouakchott", "Nouadhibou", "Rosso", "Kiffa", "Zouérate", "Atar"].map((city) => ({
  value: city,
  label: city,
}));

/** Every form control, with Zod validation messages in French on the right fields. */
export function SupplierFormDemo() {
  const { control, register, handleSubmit, formState, reset } = useForm<SupplierForm>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: "",
      phone: "+222 ",
      email: "",
      paymentTerms: "30",
      isActive: true,
      acceptsPartial: true,
      notes: "",
    },
  });
  const errors = formState.errors;

  const submit = handleSubmit(async (values) => {
    await new Promise((resolve) => setTimeout(resolve, 600));
    toast.success("Fournisseur enregistré", { description: values.name });
    reset();
  });

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-6">
      <div className="grid gap-5 md:grid-cols-2">
        <FormField label="Nom du fournisseur" required error={errors.name?.message}>
          {(control) => <Input {...control} autoComplete="organization" {...register("name")} />}
        </FormField>
        <FormField label="Téléphone" required error={errors.phone?.message}>
          {(control) => <Input {...control} type="tel" inputMode="tel" {...register("phone")} />}
        </FormField>
        <FormField label="Email" error={errors.email?.message}>
          {(control) => <Input {...control} type="email" {...register("email")} />}
        </FormField>
        <FormField
          label="Délai de livraison (jours)"
          required
          description="Utilisé tant que l'historique des commandes est trop court."
          error={errors.leadTimeDays?.message}
        >
          {(control) => (
            <Input
              {...control}
              type="number"
              inputMode="numeric"
              className="tabular-nums"
              {...register("leadTimeDays", { valueAsNumber: true })}
            />
          )}
        </FormField>
        <Controller
          control={control}
          name="category"
          render={({ field, fieldState }) => (
            <FormField label="Catégorie principale" required error={fieldState.error?.message}>
              {(control) => (
                <Select value={field.value ?? ""} onValueChange={field.onChange}>
                  <SelectTrigger {...control} className="w-full">
                    <SelectValue placeholder="Choisir une catégorie" />
                  </SelectTrigger>
                  <SelectContent>
                    {CATEGORIES.map((category) => (
                      <SelectItem key={category} value={category}>
                        {category}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              )}
            </FormField>
          )}
        />
        <Controller
          control={control}
          name="city"
          render={({ field, fieldState }) => (
            <FormField label="Ville" required error={fieldState.error?.message}>
              {(control) => (
                <Combobox
                  {...control}
                  options={CITIES}
                  value={field.value}
                  onValueChange={field.onChange}
                  placeholder="Choisir une ville"
                />
              )}
            </FormField>
          )}
        />
        <Controller
          control={control}
          name="contractStart"
          render={({ field, fieldState }) => (
            <FormField label="Début du contrat" required error={fieldState.error?.message}>
              {(control) => (
                <DatePicker {...control} value={field.value} onValueChange={field.onChange} />
              )}
            </FormField>
          )}
        />
        <Controller
          control={control}
          name="paymentTerms"
          render={({ field }) => (
            <fieldset className="flex flex-col gap-3">
              <legend className="mb-3 text-xs font-medium">Conditions de paiement</legend>
              <RadioGroup value={field.value} onValueChange={field.onChange} className="flex gap-5">
                {[
                  { value: "CASH", label: "Comptant" },
                  { value: "30", label: "30 jours" },
                  { value: "60", label: "60 jours" },
                ].map((option) => (
                  <div key={option.value} className="flex items-center gap-2">
                    <RadioGroupItem value={option.value} id={`payment-${option.value}`} />
                    <Label htmlFor={`payment-${option.value}`} className="text-sm font-normal">
                      {option.label}
                    </Label>
                  </div>
                ))}
              </RadioGroup>
            </fieldset>
          )}
        />
        <FormField label="Notes" className="md:col-span-2" error={errors.notes?.message}>
          {(control) => <Textarea {...control} rows={3} {...register("notes")} />}
        </FormField>
        <Controller
          control={control}
          name="isActive"
          render={({ field }) => (
            <div className="flex items-center justify-between gap-4 rounded-lg border border-border p-3">
              <div className="space-y-0.5">
                <Label htmlFor="supplier-active">Fournisseur actif</Label>
                <p className="text-xs text-muted-foreground">
                  Un fournisseur inactif n&apos;est plus proposé dans les commandes.
                </p>
              </div>
              <Switch id="supplier-active" checked={field.value} onCheckedChange={field.onChange} />
            </div>
          )}
        />
        <Controller
          control={control}
          name="acceptsPartial"
          render={({ field }) => (
            <div className="flex items-start gap-3 rounded-lg border border-border p-3">
              <Checkbox
                id="supplier-partial"
                checked={field.value}
                onCheckedChange={(checked) => field.onChange(checked === true)}
                className="mt-0.5"
              />
              <div className="space-y-0.5">
                <Label htmlFor="supplier-partial">Accepte les livraisons partielles</Label>
                <p className="text-xs text-muted-foreground">
                  Une commande peut être réceptionnée en plusieurs fois.
                </p>
              </div>
            </div>
          )}
        />
      </div>
      <div className="flex justify-end gap-2 border-t border-border pt-4">
        <Button type="button" variant="outline" onClick={() => reset()}>
          Annuler
        </Button>
        <Button type="submit" disabled={formState.isSubmitting}>
          {formState.isSubmitting ? <Loader2 className="animate-spin" aria-hidden /> : null}
          Enregistrer le fournisseur
        </Button>
      </div>
    </form>
  );
}
