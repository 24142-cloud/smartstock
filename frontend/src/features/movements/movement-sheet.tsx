"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { format, parse, subDays } from "date-fns";
import { Loader2 } from "lucide-react";
import { createContext, useCallback, useContext, useMemo, useState } from "react";
import { Controller, useForm, useWatch } from "react-hook-form";
import { toast } from "sonner";

import { Combobox } from "@/components/combobox";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { DatePicker } from "@/components/date-picker";
import { FormAlert } from "@/components/form-alert";
import { FormField } from "@/components/form-field";
import { useSubmitError } from "@/components/form-page";
import { SegmentedControl } from "@/components/segmented-control";
import { TimeField } from "@/components/time-field";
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
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { ErrorState } from "@/components/states/error-state";
import {
  useProductOptions,
  useSupplierOptions,
  type ProductListItem,
} from "@/features/catalog/api";
import { EMPTY, formatQuantity, zonedParts } from "@/lib/format";
import { cn } from "@/lib/utils";

import {
  MOVEMENT_TYPES,
  OUT_REASONS,
  useRecordMovement,
  type Movement,
  type MovementBody,
  type MovementType,
} from "./api";
import {
  deltaOf,
  MAX_BACKDATE_DAYS,
  movementSchema,
  toMovementBody,
  type MovementFormValues,
} from "./schemas";

const TYPE_OPTIONS = (Object.keys(MOVEMENT_TYPES) as MovementType[]).map((value) => ({
  value,
  label: MOVEMENT_TYPES[value],
}));

const SUBMIT_LABEL: Record<MovementType, string> = {
  IN: "Enregistrer l'entrée",
  OUT: "Enregistrer la sortie",
  ADJUSTMENT: "Enregistrer l'ajustement",
};

/** API fields → form fields, for the API's refusals. */
const API_FIELDS = {
  product: "product",
  movement_type: "movement_type",
  quantity: "quantity",
  reason: "reason",
  supplier: "supplier",
  occurred_at: "day",
  comment: "comment",
} as const;

export type MovementSheetOptions = { type?: MovementType; productId?: number };

const MovementSheetContext = createContext<((options?: MovementSheetOptions) => void) | null>(null);

/** Opens the movement sheet from anywhere under `MovementSheetProvider`. */
export function useMovementSheet() {
  const open = useContext(MovementSheetContext);
  if (!open) throw new Error("useMovementSheet needs a MovementSheetProvider.");
  return open;
}

function units(count: number) {
  return `${formatQuantity(count)} ${Math.abs(count) > 1 ? "unités" : "unité"}`;
}

/** « Sortie enregistrée : 8 unités. Stock restant 34. » */
function successMessage(movement: Movement) {
  const after = formatQuantity(movement.quantity_after);
  if (movement.movement_type === "OUT") {
    return `Sortie enregistrée : ${units(movement.quantity)}. Stock restant ${after}.`;
  }
  if (movement.movement_type === "IN") {
    return `Entrée enregistrée : ${units(movement.quantity)}. Stock : ${after}.`;
  }
  const sign = movement.quantity > 0 ? "+" : "−";
  return `Ajustement enregistré : ${sign}${units(Math.abs(movement.quantity))}. Stock : ${after}.`;
}

/** `yyyy-MM-dd` ↔ the calendar's local Date (the day the user picked). */
const toCalendar = (day: string) => (day ? parse(day, "yyyy-MM-dd", new Date()) : undefined);
const fromCalendar = (date: Date | undefined) => (date ? format(date, "yyyy-MM-dd") : "");

function SheetSkeleton() {
  return (
    <div className="flex flex-col gap-5 p-5" aria-busy="true">
      <Skeleton className="h-9 w-full rounded-full" />
      {[0, 1, 2, 3].map((index) => (
        <div key={index} className="space-y-2">
          <Skeleton className="h-4 w-24" />
          <Skeleton className="h-9 w-full" />
        </div>
      ))}
    </div>
  );
}

/** Loads the products (with their stock) the form picks from, then shows the form. */
function MovementFormLoader({
  initial,
  onDone,
}: {
  initial: MovementSheetOptions;
  onDone: () => void;
}) {
  const products = useProductOptions();
  if (products.isPending) return <SheetSkeleton />;
  if (products.isError) {
    return (
      <div className="p-5">
        <ErrorState onRetry={() => void products.refetch()} />
      </div>
    );
  }
  return <MovementForm initial={initial} products={products.data} onDone={onDone} />;
}

function MovementForm({
  initial,
  products,
  onDone,
}: {
  initial: MovementSheetOptions;
  products: ProductListItem[];
  onDone: () => void;
}) {
  const suppliers = useSupplierOptions();
  const record = useRecordMovement();
  // The form mounts when the sheet opens: « now » is the time it was opened.
  const [openedAt] = useState(() => new Date());
  const [confirming, setConfirming] = useState<MovementBody | null>(null);
  const today = zonedParts(openedAt);
  const initialProduct = products.find((product) => product.id === initial.productId);
  const productById = (id: string) => products.find((item) => String(item.id) === id);

  const form = useForm<MovementFormValues>({
    // The rules depend on the chosen product's stock (an exit cannot exceed it).
    resolver: (values, context, options) =>
      zodResolver(movementSchema(productById(values.product)?.quantity))(values, context, options),
    defaultValues: {
      movement_type: initial.type ?? "OUT",
      product: initial.productId ? String(initial.productId) : "",
      quantity: "",
      reason: "",
      supplier: initialProduct ? String(initialProduct.supplier.id) : "",
      day: today.day,
      time: today.time,
      comment: "",
    },
  });
  const { control, register, setValue, setError, formState } = form;
  const [type, productId, quantity] = useWatch({
    control,
    name: ["movement_type", "product", "quantity"],
  });
  const product = productById(productId);
  const delta = deltaOf({ movement_type: type, quantity });
  const after = product && delta !== null ? product.quantity + delta : null;
  const { formError, clear, fail } = useSubmitError(setError, API_FIELDS);

  const productOptions = useMemo(
    () =>
      products.map((item) => ({
        value: String(item.id),
        label: item.name,
        meta: `${formatQuantity(item.quantity)} en stock`,
        keywords: [item.reference],
      })),
    [products],
  );
  const supplierOptions = (suppliers.data ?? []).map((supplier) => ({
    value: String(supplier.id),
    label: supplier.name,
  }));

  const save = async (body: MovementBody) => {
    clear();
    try {
      const movement = await record.mutateAsync(body);
      toast.success(successMessage(movement), { description: movement.product.name });
      onDone();
    } catch (error) {
      setConfirming(null);
      fail(error);
    }
  };

  const submit = form.handleSubmit(
    (values) => {
      const body = toMovementBody(values);
      // An adjustment rewrites the stock without a physical flow: confirm it first.
      if (values.movement_type === "ADJUSTMENT") setConfirming(body);
      else return save(body);
    },
    () => clear(),
  );

  return (
    <>
      <form
        onSubmit={(event) => void submit(event)}
        noValidate
        className="flex min-h-0 flex-1 flex-col"
      >
        <div className="flex flex-1 flex-col gap-5 overflow-y-auto p-5">
          <FormAlert message={formError} />
          <Controller
            control={control}
            name="movement_type"
            render={({ field }) => (
              <SegmentedControl
                label="Type de mouvement"
                options={TYPE_OPTIONS}
                value={field.value}
                onValueChange={(value) => {
                  field.onChange(value);
                  form.clearErrors();
                }}
                className="w-full"
              />
            )}
          />
          <Controller
            control={control}
            name="product"
            render={({ field, fieldState }) => (
              <FormField label="Produit" required error={fieldState.error?.message}>
                {(controlProps) => (
                  <Combobox
                    {...controlProps}
                    options={productOptions}
                    value={field.value}
                    onValueChange={(value) => {
                      field.onChange(value);
                      const chosen = productById(value);
                      if (chosen) setValue("supplier", String(chosen.supplier.id));
                    }}
                    placeholder="Choisir un produit"
                    searchPlaceholder="Nom ou référence…"
                    emptyText="Aucun produit actif ne correspond."
                  />
                )}
              </FormField>
            )}
          />
          <FormField
            label={type === "ADJUSTMENT" ? "Écart (positif ou négatif)" : "Quantité"}
            description={
              type === "ADJUSTMENT"
                ? "Par exemple -3 pour retirer 3 unités, 5 pour en ajouter 5."
                : undefined
            }
            required
            error={formState.errors.quantity?.message}
          >
            {(controlProps) => (
              <Input
                {...controlProps}
                inputMode={type === "ADJUSTMENT" ? "text" : "numeric"}
                autoComplete="off"
                className="tabular-nums"
                {...register("quantity")}
              />
            )}
          </FormField>
          <dl
            className="grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-border bg-border text-sm tabular-nums"
            aria-live="polite"
          >
            <div className="bg-raised px-3 py-2">
              <dt className="text-xs text-muted-foreground">Disponible</dt>
              <dd className="font-medium">
                {product ? `Disponible : ${formatQuantity(product.quantity)}` : EMPTY}
              </dd>
            </div>
            <div className="bg-raised px-3 py-2">
              <dt className="text-xs text-muted-foreground">Après l&apos;opération</dt>
              <dd
                className={cn(
                  "font-medium",
                  after !== null && after < 0 && "text-destructive",
                  after !== null &&
                    product &&
                    after >= 0 &&
                    after <= product.min_threshold &&
                    "text-warning",
                )}
              >
                {after === null ? EMPTY : `Stock après opération : ${formatQuantity(after)}`}
              </dd>
            </div>
          </dl>
          {product && after !== null && after >= 0 && after <= product.min_threshold ? (
            <p className="-mt-3 text-xs text-muted-foreground">
              {after === 0
                ? "Le produit sera en rupture : une alerte s'ouvrira."
                : `Sous le seuil minimal (${formatQuantity(product.min_threshold)}) : une alerte « Stock faible » s'ouvrira si elle ne l'est pas déjà.`}
            </p>
          ) : null}
          {type === "OUT" ? (
            <Controller
              control={control}
              name="reason"
              render={({ field, fieldState }) => (
                <FormField label="Motif" required error={fieldState.error?.message}>
                  {(controlProps) => (
                    <Select value={field.value} onValueChange={field.onChange}>
                      <SelectTrigger {...controlProps} className="w-full">
                        <SelectValue placeholder="Choisir un motif" />
                      </SelectTrigger>
                      <SelectContent>
                        {Object.entries(OUT_REASONS).map(([value, label]) => (
                          <SelectItem key={value} value={value}>
                            {label}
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
                <FormField
                  label="Fournisseur"
                  description="Par défaut, le fournisseur principal du produit."
                  error={fieldState.error?.message}
                >
                  {(controlProps) => (
                    <Combobox
                      {...controlProps}
                      options={supplierOptions}
                      value={field.value}
                      onValueChange={field.onChange}
                      placeholder="Choisir un fournisseur"
                      searchPlaceholder="Nom du fournisseur…"
                    />
                  )}
                </FormField>
              )}
            />
          ) : null}
          <div className="grid grid-cols-[1fr_7.5rem] items-start gap-3">
            <Controller
              control={control}
              name="day"
              render={({ field, fieldState }) => (
                <FormField
                  label="Date de l'opération"
                  description={`Jusqu'à ${MAX_BACKDATE_DAYS} jours en arrière, jamais dans le futur.`}
                  error={fieldState.error?.message}
                >
                  {(controlProps) => (
                    <DatePicker
                      {...controlProps}
                      value={toCalendar(field.value)}
                      onValueChange={(date) => field.onChange(fromCalendar(date))}
                      disabled={[
                        { after: toCalendar(today.day) ?? openedAt },
                        { before: subDays(toCalendar(today.day) ?? openedAt, MAX_BACKDATE_DAYS) },
                      ]}
                    />
                  )}
                </FormField>
              )}
            />
            <Controller
              control={control}
              name="time"
              render={({ field, fieldState }) => (
                <FormField label="Heure" error={fieldState.error?.message}>
                  {(controlProps) => (
                    <TimeField
                      {...controlProps}
                      ref={field.ref}
                      name={field.name}
                      value={field.value}
                      onValueChange={field.onChange}
                      onBlur={field.onBlur}
                    />
                  )}
                </FormField>
              )}
            />
          </div>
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
          <Button type="button" variant="outline" onClick={onDone}>
            Annuler
          </Button>
          <Button type="submit" disabled={record.isPending}>
            {record.isPending && !confirming ? (
              <Loader2 className="animate-spin" aria-hidden />
            ) : null}
            {SUBMIT_LABEL[type]}
          </Button>
        </SheetFooter>
      </form>
      <ConfirmDialog
        open={confirming !== null}
        onClose={() => setConfirming(null)}
        title="Confirmer l'ajustement"
        description={
          <>
            Le stock de {product?.name ?? "ce produit"} passera de{" "}
            {product ? formatQuantity(product.quantity) : EMPTY} à{" "}
            {after === null ? EMPTY : formatQuantity(after)}. Le mouvement ne pourra pas être
            modifié : il reste dans l&apos;historique et le journal d&apos;audit.
          </>
        }
        confirmLabel="Enregistrer l'ajustement"
        onConfirm={() => (confirming ? save(confirming) : Promise.resolve())}
      />
    </>
  );
}

/**
 * The stock movement side sheet (entry, exit or adjustment), available everywhere under
 * the signed-in shell: header button, product page, ⌘K. The form is mounted at each
 * opening, so it always starts fresh with « now » as the date.
 */
export function MovementSheetProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<{ open: boolean; options: MovementSheetOptions; key: number }>(
    { open: false, options: {}, key: 0 },
  );
  const open = useCallback(
    (options: MovementSheetOptions = {}) =>
      setState((current) => ({ open: true, options, key: current.key + 1 })),
    [],
  );
  const close = useCallback(() => setState((current) => ({ ...current, open: false })), []);

  return (
    <MovementSheetContext.Provider value={open}>
      {children}
      <Sheet open={state.open} onOpenChange={(next) => (next ? undefined : close())}>
        <SheetContent className="w-full gap-0 sm:max-w-md">
          <SheetHeader className="border-b border-border p-5">
            <SheetTitle className="text-base">Nouveau mouvement de stock</SheetTitle>
            <SheetDescription>
              Le stock est mis à jour dès l&apos;enregistrement. Une erreur se corrige par un
              ajustement.
            </SheetDescription>
          </SheetHeader>
          {state.open ? (
            <MovementFormLoader key={state.key} initial={state.options} onDone={close} />
          ) : null}
        </SheetContent>
      </Sheet>
    </MovementSheetContext.Provider>
  );
}
