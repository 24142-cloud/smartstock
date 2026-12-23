"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { subDays } from "date-fns";
import { Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Controller, useForm, useWatch } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { Combobox } from "@/components/combobox";
import { DatePicker } from "@/components/date-picker";
import { FormField } from "@/components/form-field";
import { SegmentedControl } from "@/components/segmented-control";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";
import { formatQuantity } from "@/lib/format";
import { cn } from "@/lib/utils";

import { PRODUCTS, SUPPLIERS } from "../_data/sample";

export type MovementType = "IN" | "OUT" | "ADJUSTMENT";

const TYPES = [
  { value: "IN", label: "Entrée" },
  { value: "OUT", label: "Sortie" },
  { value: "ADJUSTMENT", label: "Ajustement" },
] as const;

const REASONS = [
  { value: "SALE", label: "Vente" },
  { value: "INTERNAL_USE", label: "Usage interne" },
  { value: "LOSS", label: "Perte ou casse" },
  { value: "RETURN_TO_SUPPLIER", label: "Retour fournisseur" },
] as const;

const SUBMIT_LABEL: Record<MovementType, string> = {
  IN: "Enregistrer l'entrée",
  OUT: "Enregistrer la sortie",
  ADJUSTMENT: "Enregistrer l'ajustement",
};

/** Same rules as the API (docs/api/endpoints.md, movements/). */
const schema = z
  .object({
    type: z.enum(["IN", "OUT", "ADJUSTMENT"]),
    productId: z.string({ error: "Choisissez un produit." }).min(1, "Choisissez un produit."),
    quantity: z
      .number({ error: "Saisissez une quantité." })
      .int("La quantité doit être un nombre entier."),
    reason: z.string().optional(),
    supplier: z.string().optional(),
    occurredAt: z.date({ error: "Choisissez une date." }),
    comment: z.string().trim().max(500, "500 caractères au maximum."),
  })
  .superRefine(
    (value, ctx) => {
      const product = PRODUCTS.find((item) => item.id === value.productId);
      if (value.type !== "ADJUSTMENT" && value.quantity <= 0) {
        ctx.addIssue({
          code: "custom",
          path: ["quantity"],
          message: "La quantité doit être positive.",
        });
      }
      if (value.type === "ADJUSTMENT" && value.quantity === 0) {
        ctx.addIssue({
          code: "custom",
          path: ["quantity"],
          message: "Un ajustement ne peut pas être nul.",
        });
      }
      if (product && value.type === "OUT" && value.quantity > product.quantity) {
        ctx.addIssue({
          code: "custom",
          path: ["quantity"],
          message: `Stock insuffisant : ${formatQuantity(product.quantity)} unités disponibles.`,
        });
      }
      if (product && value.type === "ADJUSTMENT" && product.quantity + value.quantity < 0) {
        ctx.addIssue({
          code: "custom",
          path: ["quantity"],
          message: "Le stock ne peut pas devenir négatif.",
        });
      }
      if (value.type === "OUT" && !value.reason) {
        ctx.addIssue({
          code: "custom",
          path: ["reason"],
          message: "Choisissez le motif de la sortie.",
        });
      }
      if (value.type === "IN" && !value.supplier) {
        ctx.addIssue({ code: "custom", path: ["supplier"], message: "Choisissez le fournisseur." });
      }
      if (value.type === "ADJUSTMENT" && value.comment.length === 0) {
        ctx.addIssue({
          code: "custom",
          path: ["comment"],
          message: "Expliquez la raison de l'ajustement.",
        });
      }
    },
    // Run even when basic checks fail, so every error shows at the first submit.
    { when: () => true },
  );

type MovementForm = z.infer<typeof schema>;

/** Stock movement side sheet (blueprint « Forms »), with live availability. */
export function MovementSheet({
  open,
  onOpenChange,
  initialType,
  initialProductId,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  initialType: MovementType;
  initialProductId?: string;
}) {
  const [today, setToday] = useState<Date | null>(null);
  const [confirming, setConfirming] = useState(false);
  const form = useForm<MovementForm>({
    resolver: zodResolver(schema),
    defaultValues: { type: initialType, comment: "" },
  });
  const { control, handleSubmit, reset, formState, register } = form;
  const [type, productId, quantity] = useWatch({
    control,
    name: ["type", "productId", "quantity"],
  });
  const product = PRODUCTS.find((item) => item.id === productId);
  const delta = Number.isFinite(quantity) ? (type === "OUT" ? -quantity : quantity) : 0;
  const after = product ? product.quantity + delta : null;

  useEffect(() => {
    if (!open) return;
    const now = new Date();
    const frame = requestAnimationFrame(() => {
      setToday(now);
      reset({ type: initialType, productId: initialProductId, comment: "", occurredAt: now });
    });
    return () => cancelAnimationFrame(frame);
  }, [open, initialType, initialProductId, reset]);

  const save = async (values: MovementForm) => {
    await new Promise((resolve) => setTimeout(resolve, 600));
    const name = PRODUCTS.find((item) => item.id === values.productId)?.name ?? "";
    const label = TYPES.find((item) => item.value === values.type)?.label ?? "";
    toast.success(`${label} enregistrée`, {
      description: `${formatQuantity(Math.abs(values.quantity))} × ${name}`,
    });
    setConfirming(false);
    onOpenChange(false);
  };
  const submit = handleSubmit((values) => {
    if (values.type === "ADJUSTMENT" && !confirming) {
      setConfirming(true);
      return;
    }
    return save(values);
  });

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent className="w-full gap-0 sm:max-w-md">
        <SheetHeader className="border-b border-border p-5">
          <SheetTitle className="text-base">Nouveau mouvement de stock</SheetTitle>
          <SheetDescription>
            Le stock est mis à jour dès l&apos;enregistrement. Une erreur se corrige par un
            ajustement.
          </SheetDescription>
        </SheetHeader>
        <form onSubmit={submit} noValidate className="flex min-h-0 flex-1 flex-col">
          <div className="flex flex-1 flex-col gap-5 overflow-y-auto p-5">
            <Controller
              control={control}
              name="type"
              render={({ field }) => (
                <SegmentedControl
                  label="Type de mouvement"
                  options={TYPES}
                  value={field.value}
                  onValueChange={field.onChange}
                  className="w-full"
                />
              )}
            />
            <Controller
              control={control}
              name="productId"
              render={({ field, fieldState }) => (
                <FormField label="Produit" required error={fieldState.error?.message}>
                  {(controlProps) => (
                    <Combobox
                      {...controlProps}
                      options={PRODUCTS.map((item) => ({
                        value: item.id,
                        label: item.name,
                        meta: `${formatQuantity(item.quantity)} en stock`,
                        keywords: [item.reference],
                      }))}
                      value={field.value}
                      onValueChange={field.onChange}
                      placeholder="Choisir un produit"
                      searchPlaceholder="Nom ou référence…"
                    />
                  )}
                </FormField>
              )}
            />
            <FormField
              label={type === "ADJUSTMENT" ? "Écart (positif ou négatif)" : "Quantité"}
              required
              error={formState.errors.quantity?.message}
            >
              {(controlProps) => (
                <Input
                  {...controlProps}
                  type="number"
                  inputMode="numeric"
                  step={1}
                  className="tabular-nums"
                  {...register("quantity", { valueAsNumber: true })}
                />
              )}
            </FormField>
            <dl
              data-numeric
              className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-border bg-border text-sm"
            >
              <div className="bg-raised px-3 py-2">
                <dt className="text-xs text-muted-foreground">Disponible</dt>
                <dd className="font-medium">{product ? formatQuantity(product.quantity) : "—"}</dd>
              </div>
              <div className="bg-raised px-3 py-2">
                <dt className="text-xs text-muted-foreground">Stock après opération</dt>
                <dd
                  className={cn(
                    "font-medium",
                    after !== null && after < 0 && "text-destructive",
                    after !== null &&
                      product &&
                      after >= 0 &&
                      after <= product.minThreshold &&
                      "text-warning",
                  )}
                >
                  {after === null ? "—" : formatQuantity(after)}
                </dd>
              </div>
            </dl>
            {type === "OUT" ? (
              <Controller
                control={control}
                name="reason"
                render={({ field, fieldState }) => (
                  <FormField label="Motif" required error={fieldState.error?.message}>
                    {(controlProps) => (
                      <Select value={field.value ?? ""} onValueChange={field.onChange}>
                        <SelectTrigger {...controlProps} className="w-full">
                          <SelectValue placeholder="Choisir un motif" />
                        </SelectTrigger>
                        <SelectContent>
                          {REASONS.map((reason) => (
                            <SelectItem key={reason.value} value={reason.value}>
                              {reason.label}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    )}
                  </FormField>
                )}
              />
            ) : null}
            {type === "IN" ? (
              <Controller
                control={control}
                name="supplier"
                render={({ field, fieldState }) => (
                  <FormField label="Fournisseur" required error={fieldState.error?.message}>
                    {(controlProps) => (
                      <Combobox
                        {...controlProps}
                        options={SUPPLIERS.map((supplier) => ({
                          value: supplier.name,
                          label: supplier.name,
                        }))}
                        value={field.value}
                        onValueChange={field.onChange}
                        placeholder="Choisir un fournisseur"
                      />
                    )}
                  </FormField>
                )}
              />
            ) : null}
            <Controller
              control={control}
              name="occurredAt"
              render={({ field, fieldState }) => (
                <FormField
                  label="Date de l'opération"
                  description="Jusqu'à 7 jours en arrière, jamais dans le futur."
                  error={fieldState.error?.message}
                >
                  {(controlProps) => (
                    <DatePicker
                      {...controlProps}
                      value={field.value}
                      onValueChange={field.onChange}
                      disabled={
                        today ? [{ after: today }, { before: subDays(today, 7) }] : undefined
                      }
                    />
                  )}
                </FormField>
              )}
            />
            <FormField
              label="Commentaire"
              required={type === "ADJUSTMENT"}
              description={
                type === "ADJUSTMENT"
                  ? "Obligatoire : l'ajustement est tracé et contrôlé par la détection d'anomalies."
                  : undefined
              }
              error={formState.errors.comment?.message}
            >
              {(controlProps) => <Textarea {...controlProps} rows={3} {...register("comment")} />}
            </FormField>
          </div>
          <SheetFooter className="flex-row justify-end gap-2 border-t border-border p-4">
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              Annuler
            </Button>
            <Button type="submit" disabled={formState.isSubmitting}>
              {formState.isSubmitting ? <Loader2 className="animate-spin" aria-hidden /> : null}
              {SUBMIT_LABEL[type]}
            </Button>
          </SheetFooter>
        </form>
        <AlertDialog open={confirming} onOpenChange={setConfirming}>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>Confirmer l&apos;ajustement</AlertDialogTitle>
              <AlertDialogDescription>
                Le stock de {product?.name ?? "ce produit"} passera de{" "}
                {product ? formatQuantity(product.quantity) : "—"} à{" "}
                {after === null ? "—" : formatQuantity(after)}. Le mouvement ne pourra pas être
                modifié.
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel>Revenir au formulaire</AlertDialogCancel>
              <AlertDialogAction onClick={() => void submit()}>
                Enregistrer l&apos;ajustement
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      </SheetContent>
    </Sheet>
  );
}
