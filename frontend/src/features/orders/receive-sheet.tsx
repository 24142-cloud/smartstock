"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { format, parse, subDays } from "date-fns";
import { Loader2 } from "lucide-react";
import { useState } from "react";
import { Controller, useForm, useWatch } from "react-hook-form";
import { toast } from "sonner";

import { DatePicker } from "@/components/date-picker";
import { FormAlert } from "@/components/form-alert";
import { FormField } from "@/components/form-field";
import { TimeField } from "@/components/time-field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";
import { MAX_BACKDATE_DAYS } from "@/features/movements/schemas";
import { formatQuantity, zonedParts } from "@/lib/format";

import { useReceiveOrder, type PurchaseOrderDetail } from "./api";
import { applyLineErrors } from "./form-errors";
import { receptionSchema, toReceiveBody, type ReceptionFormValues } from "./schemas";

const FIELDS = { received_at: "day", comment: "comment" } as const;

const toCalendar = (day: string) => (day ? parse(day, "yyyy-MM-dd", new Date()) : undefined);
const fromCalendar = (date: Date | undefined) => (date ? format(date, "yyyy-MM-dd") : "");

const units = (count: number) => `${formatQuantity(count)} ${count > 1 ? "unités" : "unité"}`;

function ReceptionForm({ order, onDone }: { order: PurchaseOrderDetail; onDone: () => void }) {
  const receive = useReceiveOrder();
  const [formError, setFormError] = useState<string | null>(null);
  // The form mounts when the sheet opens: « now » is the time it was opened.
  const [openedAt] = useState(() => new Date());
  const now = zonedParts(openedAt);
  const open = order.lines.filter((line) => line.remaining_qty > 0);

  const form = useForm<ReceptionFormValues>({
    resolver: zodResolver(receptionSchema(order)),
    defaultValues: {
      lines: open.map((line) => ({ line: line.id, quantity: String(line.remaining_qty) })),
      day: now.day,
      time: now.time,
      comment: "",
    },
  });
  const { control, register, setValue, handleSubmit, formState, setError } = form;
  const quantities = useWatch({ control, name: "lines" });
  const total = quantities.reduce(
    (sum, entry) => sum + (/^\d+$/.test(entry.quantity.trim()) ? Number(entry.quantity) : 0),
    0,
  );
  const fill = (all: boolean) =>
    open.forEach((line, index) =>
      setValue(`lines.${index}.quantity`, all ? String(line.remaining_qty) : "0", {
        shouldValidate: formState.isSubmitted,
      }),
    );

  const submit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      const saved = await receive.mutateAsync({ id: order.id, body: toReceiveBody(values, now) });
      toast.success(`Réception enregistrée : ${units(total)}.`, {
        description: `${saved.number} · ${saved.status_display}`,
      });
      onDone();
    } catch (error) {
      setFormError(applyLineErrors(error, setError, FIELDS));
    }
  });

  const today = toCalendar(now.day) ?? openedAt;
  const linesError = formState.errors.lines?.root?.message ?? formState.errors.lines?.message;
  return (
    <form
      onSubmit={(event) => void submit(event)}
      noValidate
      className="flex min-h-0 flex-1 flex-col"
    >
      <div className="flex flex-1 flex-col gap-5 overflow-y-auto p-5">
        <FormAlert message={formError} />
        <div className="flex items-center justify-between gap-3">
          <p className="text-sm font-medium">Quantités reçues</p>
          <div className="flex gap-1">
            <Button type="button" variant="ghost" size="sm" onClick={() => fill(true)}>
              Tout le reste
            </Button>
            <Button type="button" variant="ghost" size="sm" onClick={() => fill(false)}>
              Vider
            </Button>
          </div>
        </div>
        {linesError ? (
          <p role="alert" className="-mt-3 text-sm text-destructive">
            {linesError}
          </p>
        ) : null}
        <ul className="flex flex-col divide-y divide-border rounded-lg border border-border">
          {open.map((line, index) => (
            <li key={line.id} className="grid grid-cols-[minmax(0,1fr)_6.5rem] gap-3 p-3">
              <div className="min-w-0 leading-tight">
                <p className="truncate text-sm font-medium">{line.product.name}</p>
                <p className="text-xs text-muted-foreground tabular-nums">
                  Reste {formatQuantity(line.remaining_qty)} sur {formatQuantity(line.quantity)}
                </p>
              </div>
              <FormField
                label={`Quantité reçue, ${line.product.name}`}
                error={formState.errors.lines?.[index]?.quantity?.message}
                className="[&>label]:sr-only"
              >
                {(c) => (
                  <Input
                    {...c}
                    inputMode="numeric"
                    autoComplete="off"
                    className="text-right tabular-nums"
                    {...register(`lines.${index}.quantity`)}
                  />
                )}
              </FormField>
            </li>
          ))}
        </ul>
        <p className="-mt-2 text-right text-sm tabular-nums" aria-live="polite">
          <span className="text-muted-foreground">Total reçu : </span>
          <span className="font-medium">{units(total)}</span>
        </p>
        <div className="grid grid-cols-[1fr_7.5rem] items-start gap-3">
          <Controller
            control={control}
            name="day"
            render={({ field, fieldState }) => (
              <FormField
                label="Date de réception"
                description={`Jusqu'à ${MAX_BACKDATE_DAYS} jours en arrière, jamais avant la commande.`}
                error={fieldState.error?.message}
              >
                {(c) => (
                  <DatePicker
                    {...c}
                    value={toCalendar(field.value)}
                    onValueChange={(date) => field.onChange(fromCalendar(date))}
                    disabled={[{ after: today }, { before: subDays(today, MAX_BACKDATE_DAYS) }]}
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
                {(c) => (
                  <TimeField
                    {...c}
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
          description={`Repris sur chaque entrée de stock ; par défaut « Réception de la commande ${order.number} ».`}
          error={formState.errors.comment?.message}
        >
          {(c) => <Textarea {...c} rows={2} {...register("comment")} />}
        </FormField>
      </div>
      <SheetFooter className="flex-row justify-end gap-2 border-t border-border p-4">
        <Button type="button" variant="outline" onClick={onDone}>
          Annuler
        </Button>
        <Button type="submit" disabled={receive.isPending}>
          {receive.isPending ? <Loader2 className="animate-spin" aria-hidden /> : null}
          Enregistrer la réception
        </Button>
      </SheetFooter>
    </form>
  );
}

/**
 * « Réceptionner »: one quantity per line still expected, prefilled with what remains.
 * Each received line becomes a stock entry; the order turns « Partiellement reçue » or
 * « Reçue ».
 */
export function ReceiveSheet({
  order,
  open,
  onOpenChange,
}: {
  order: PurchaseOrderDetail;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent className="w-full gap-0 sm:max-w-md">
        <SheetHeader className="border-b border-border p-5">
          <SheetTitle className="text-base">Réceptionner {order.number}</SheetTitle>
          <SheetDescription>
            Saisissez ce qui est arrivé : le stock augmente ligne par ligne, le reste reste en
            commande.
          </SheetDescription>
        </SheetHeader>
        {open ? <ReceptionForm order={order} onDone={() => onOpenChange(false)} /> : null}
      </SheetContent>
    </Sheet>
  );
}
