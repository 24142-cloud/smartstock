"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { addDays, format, parse } from "date-fns";
import { Plus, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { Controller, useFieldArray, useForm, useWatch } from "react-hook-form";
import { toast } from "sonner";

import { Combobox } from "@/components/combobox";
import { DatePicker } from "@/components/date-picker";
import { FormAlert } from "@/components/form-alert";
import { FormField } from "@/components/form-field";
import { FormFooter, FormSection } from "@/components/form-page";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useSupplierOptions, type ProductListItem } from "@/features/catalog/api";
import { EMPTY, formatCurrency, formatQuantity, zonedParts } from "@/lib/format";

import { useCreateOrder, useLeadTimeStats, useUpdateOrder, type PurchaseOrderDetail } from "./api";
import { applyLineErrors } from "./form-errors";
import {
  emptyLine,
  lineTotal,
  MAX_ORDER_LINES,
  moneyInput,
  orderSchema,
  orderTotal,
  toOrderBody,
  type OrderFormValues,
} from "./schemas";

const FIELDS = { supplier: "supplier", expected_at: "expected_at", notes: "notes" } as const;

const toCalendar = (day: string) => (day ? parse(day, "yyyy-MM-dd", new Date()) : undefined);
const fromCalendar = (date: Date | undefined) => (date ? format(date, "yyyy-MM-dd") : "");

export type OrderPrefill = { supplier?: number; product?: ProductListItem | null };

function defaultsOf(order?: PurchaseOrderDetail, prefill?: OrderPrefill): OrderFormValues {
  if (order) {
    return {
      supplier: String(order.supplier.id),
      expected_at: order.expected_at ?? "",
      notes: order.notes,
      lines: order.lines.map((line) => ({
        product: String(line.product.id),
        quantity: String(line.quantity),
        unit_cost: moneyInput(line.unit_cost),
      })),
    };
  }
  const product = prefill?.product;
  return {
    supplier: product
      ? String(product.supplier.id)
      : prefill?.supplier
        ? String(prefill.supplier)
        : "",
    expected_at: "",
    notes: "",
    lines: [
      product
        ? { product: String(product.id), quantity: "", unit_cost: moneyInput(product.unit_price) }
        : emptyLine(),
    ],
  };
}

/** « Vide : livraison prévue le 03/01/2027, selon le délai mesuré de 8 jours. » */
function DefaultDateHint({ supplierId, today }: { supplierId: number | null; today: Date }) {
  const stats = useLeadTimeStats(supplierId);
  if (supplierId === null) return "Choisissez d'abord le fournisseur.";
  if (!stats.data) return "Laissez vide pour la calculer d'après le délai du fournisseur.";
  const days = Math.ceil(stats.data.effective_days);
  const day = addDays(today, days);
  return `Laissez vide : ${format(day, "dd/MM/yyyy")}, d'après le délai ${
    stats.data.source === "HISTORY" ? "mesuré" : "annoncé"
  } de ${formatQuantity(days)} ${days > 1 ? "jours" : "jour"}.`;
}

/**
 * « Nouvelle commande » / « Modifier la commande »: the supplier, then its products with a
 * quantity and a unit cost each (the product price by default), the expected date and notes.
 * A pending order keeps its supplier; its lines are replaced as a whole.
 */
export function OrderForm({
  order,
  prefill,
  products,
}: {
  order?: PurchaseOrderDetail;
  prefill?: OrderPrefill;
  products: ProductListItem[];
}) {
  const router = useRouter();
  const create = useCreateOrder();
  const update = useUpdateOrder();
  const suppliers = useSupplierOptions();
  const [formError, setFormError] = useState<string | null>(null);
  const [openedAt] = useState(() => new Date());
  const today = toCalendar(zonedParts(openedAt).day) ?? openedAt;

  const form = useForm<OrderFormValues>({
    resolver: zodResolver(orderSchema),
    defaultValues: defaultsOf(order, prefill),
  });
  const { control, register, setValue, getValues, handleSubmit, formState, setError } = form;
  const lines = useFieldArray({ control, name: "lines" });
  const [supplierValue, watchedLines] = useWatch({ control, name: ["supplier", "lines"] });
  const supplierId = supplierValue ? Number(supplierValue) : null;

  const productById = useMemo(
    () => new Map(products.map((product) => [String(product.id), product])),
    [products],
  );
  const productOptions = useMemo(
    () =>
      products
        .filter((product) => product.supplier.id === supplierId)
        .map((product) => ({
          value: String(product.id),
          label: product.name,
          meta: `${formatQuantity(product.quantity)} en stock`,
          keywords: [product.reference],
        })),
    [products, supplierId],
  );
  const supplierOptions = (suppliers.data ?? []).map((supplier) => ({
    value: String(supplier.id),
    label: supplier.name,
    meta: `${supplier.lead_time_days} j`,
  }));

  /** Another supplier: its products only. Lines of the previous one are dropped. */
  const changeSupplier = (value: string) => {
    setValue("supplier", value, { shouldValidate: formState.isSubmitted });
    const kept = getValues("lines").filter(
      (line) => line.product && productById.get(line.product)?.supplier.id === Number(value),
    );
    lines.replace(kept.length > 0 ? kept : [emptyLine()]);
  };

  const pickProduct = (index: number, value: string) => {
    setValue(`lines.${index}.product`, value, { shouldValidate: formState.isSubmitted });
    const product = productById.get(value);
    if (product) {
      setValue(`lines.${index}.unit_cost`, moneyInput(product.unit_price), {
        shouldValidate: formState.isSubmitted,
      });
    }
  };

  const submit = handleSubmit(async (values) => {
    setFormError(null);
    const body = toOrderBody(values);
    try {
      const saved = order
        ? await update.mutateAsync({
            id: order.id,
            body: {
              // An emptied date is not sent: the order keeps its expected date.
              ...(body.expected_at ? { expected_at: body.expected_at } : {}),
              notes: body.notes,
              lines: body.lines,
            },
          })
        : await create.mutateAsync(body);
      toast.success(order ? "Commande enregistrée" : "Commande créée", {
        description: `${saved.number} · ${saved.supplier.name}`,
      });
      router.push(`/commandes/${saved.id}`);
    } catch (error) {
      setFormError(applyLineErrors(error, setError, FIELDS));
    }
  });

  const total = orderTotal(watchedLines);
  const units = watchedLines.reduce(
    (sum, line) => sum + (/^\d+$/.test(line.quantity.trim()) ? Number(line.quantity) : 0),
    0,
  );
  const linesError = formState.errors.lines?.root?.message ?? formState.errors.lines?.message;
  const cancelHref = order ? `/commandes/${order.id}` : "/commandes";

  return (
    <form method="post" onSubmit={submit} noValidate className="flex flex-col gap-4">
      <FormAlert message={formError} />
      <div className="rounded-xl bg-card shadow-card">
        <FormSection
          title="Fournisseur"
          description="Une commande va à un seul fournisseur : seuls ses produits peuvent y figurer."
        >
          {order ? (
            <FormField
              label="Fournisseur"
              description="Le fournisseur d'une commande ne change pas."
            >
              {(c) => <Input {...c} value={order.supplier.name} readOnly disabled />}
            </FormField>
          ) : (
            <Controller
              control={control}
              name="supplier"
              render={({ field, fieldState }) => (
                <FormField label="Fournisseur" required error={fieldState.error?.message}>
                  {(c) => (
                    <Combobox
                      {...c}
                      options={supplierOptions}
                      value={field.value}
                      onValueChange={changeSupplier}
                      placeholder="Choisir un fournisseur"
                      searchPlaceholder="Rechercher un fournisseur…"
                      emptyText="Aucun fournisseur actif."
                    />
                  )}
                </FormField>
              )}
            />
          )}
          <Controller
            control={control}
            name="expected_at"
            render={({ field, fieldState }) => (
              <FormField
                label="Livraison prévue"
                description={order ? "Au plus tôt le jour de la commande." : undefined}
                error={fieldState.error?.message}
              >
                {(c) => (
                  <div className="space-y-1.5">
                    <DatePicker
                      {...c}
                      value={toCalendar(field.value)}
                      onValueChange={(date) => field.onChange(fromCalendar(date))}
                      placeholder="Calculée automatiquement"
                      disabled={{
                        before: order
                          ? (toCalendar(zonedParts(new Date(order.ordered_at)).day) ?? today)
                          : today,
                      }}
                    />
                    {!order && !fieldState.error ? (
                      <p className="text-sm text-muted-foreground">
                        <DefaultDateHint supplierId={supplierId} today={today} />
                      </p>
                    ) : null}
                  </div>
                )}
              </FormField>
            )}
          />
        </FormSection>
        <section className="flex flex-col gap-4 border-b border-border p-6">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div className="space-y-1">
              <h2 className="text-headline font-bold">Lignes</h2>
              <p className="text-sm text-muted-foreground">
                Un produit par ligne ; le coût unitaire reprend le prix du produit, modifiable.
              </p>
            </div>
            <Button
              type="button"
              variant="outline"
              onClick={() => lines.append(emptyLine())}
              disabled={supplierId === null || lines.fields.length >= MAX_ORDER_LINES}
            >
              <Plus strokeWidth={1.5} aria-hidden />
              Ajouter une ligne
            </Button>
          </div>
          {linesError ? (
            <p role="alert" className="text-sm text-destructive">
              {linesError}
            </p>
          ) : null}
          <div
            aria-hidden
            className="hidden grid-cols-[minmax(0,1fr)_7rem_9rem_9rem_2.25rem] gap-3 px-1 text-xs text-muted-foreground md:grid"
          >
            <span>Produit</span>
            <span className="text-right">Quantité</span>
            <span className="text-right">Coût unitaire (MRU)</span>
            <span className="text-right">Total de la ligne</span>
            <span />
          </div>
          <ol className="flex flex-col gap-3" aria-label="Lignes de la commande">
            {lines.fields.map((line, index) => {
              const errors = formState.errors.lines?.[index];
              const amount = lineTotal(watchedLines[index] ?? emptyLine());
              const position = index + 1;
              return (
                <li
                  key={line.id}
                  className="grid grid-cols-2 items-start gap-3 rounded-lg border border-border p-3 md:grid-cols-[minmax(0,1fr)_7rem_9rem_9rem_2.25rem] md:border-0 md:p-0"
                >
                  <Controller
                    control={control}
                    name={`lines.${index}.product`}
                    render={({ field }) => (
                      <FormField
                        label={`Produit, ligne ${position}`}
                        error={errors?.product?.message}
                        className="col-span-2 md:col-span-1 [&>label]:sr-only"
                      >
                        {(c) => (
                          <Combobox
                            {...c}
                            options={productOptions}
                            value={field.value}
                            onValueChange={(value) => pickProduct(index, value)}
                            placeholder={
                              supplierId === null
                                ? "Choisissez le fournisseur"
                                : "Choisir un produit"
                            }
                            searchPlaceholder="Nom ou référence…"
                            emptyText="Ce fournisseur ne livre aucun produit actif correspondant."
                          />
                        )}
                      </FormField>
                    )}
                  />
                  <FormField
                    label={`Quantité, ligne ${position}`}
                    error={errors?.quantity?.message}
                    className="[&>label]:sr-only"
                  >
                    {(c) => (
                      <Input
                        {...c}
                        inputMode="numeric"
                        autoComplete="off"
                        className="text-right tabular-nums"
                        disabled={supplierId === null}
                        {...register(`lines.${index}.quantity`)}
                      />
                    )}
                  </FormField>
                  <FormField
                    label={`Coût unitaire, ligne ${position}`}
                    error={errors?.unit_cost?.message}
                    className="[&>label]:sr-only"
                  >
                    {(c) => (
                      <Input
                        {...c}
                        inputMode="decimal"
                        autoComplete="off"
                        className="text-right tabular-nums"
                        disabled={supplierId === null}
                        {...register(`lines.${index}.unit_cost`)}
                      />
                    )}
                  </FormField>
                  <p
                    className="flex h-9 items-center justify-end text-sm font-medium tabular-nums"
                    aria-label={`Total de la ligne ${position}`}
                  >
                    {amount === null ? EMPTY : formatCurrency(amount)}
                  </p>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    className="justify-self-end"
                    aria-label={`Retirer la ligne ${position}`}
                    disabled={lines.fields.length === 1}
                    onClick={() => lines.remove(index)}
                  >
                    <Trash2 strokeWidth={1.5} aria-hidden />
                  </Button>
                </li>
              );
            })}
          </ol>
          <dl className="flex flex-wrap items-baseline justify-end gap-x-8 gap-y-1 border-t border-border pt-4 text-sm tabular-nums">
            <div className="flex items-baseline gap-2">
              <dt className="text-muted-foreground">Unités</dt>
              <dd className="font-medium">{formatQuantity(units)}</dd>
            </div>
            <div className="flex items-baseline gap-2">
              <dt className="text-muted-foreground">Total de la commande</dt>
              <dd className="text-headline font-bold" data-testid="order-total">
                {formatCurrency(total)}
              </dd>
            </div>
          </dl>
        </section>
        <FormSection
          title="Remarques"
          description="Conditions, contact de livraison ou toute information utile à la réception."
        >
          <FormField
            label="Remarques"
            className="md:col-span-2"
            error={formState.errors.notes?.message}
          >
            {(c) => <Textarea {...c} rows={3} {...register("notes")} />}
          </FormField>
        </FormSection>
      </div>
      <FormFooter
        pending={formState.isSubmitting}
        submitLabel={order ? "Enregistrer les modifications" : "Créer la commande"}
        cancelHref={cancelHref}
      />
      {products.length === 0 ? (
        <p role="status" className="text-sm text-muted-foreground">
          Aucun produit actif dans le catalogue.{" "}
          <Link href="/produits" className="text-link underline underline-offset-2">
            Voir les produits
          </Link>
        </p>
      ) : null}
    </form>
  );
}
