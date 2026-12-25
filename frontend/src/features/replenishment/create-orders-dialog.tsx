"use client";

import { Loader2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";

import { FormAlert } from "@/components/form-alert";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { ApiError, messageOf } from "@/lib/api/client";
import { countLabel, formatCurrency, formatQuantity } from "@/lib/format";

import { useCreateOrdersFromRecommendations, useRecommendation, type Recommendation } from "./api";

const MAX_QUANTITY = 1_000_000;

type Line = { quantity: string; unitCost: string };
type LineErrors = { quantity?: string; unitCost?: string };

/** « 410,50 » or « 410.50 » → 410.5; `null` when it is not a valid amount. */
function parseAmount(text: string): number | null {
  const normalized = text.replace(/\s|\u00a0/g, "").replace(",", ".");
  if (!/^\d+(\.\d{1,2})?$/.test(normalized)) return null;
  return Number(normalized);
}

function lineErrors(line: Line): LineErrors {
  const errors: LineErrors = {};
  const quantity = line.quantity.trim();
  if (!/^\d+$/.test(quantity) || Number(quantity) < 1) {
    errors.quantity = "Saisissez un nombre entier d'au moins 1.";
  } else if (Number(quantity) > MAX_QUANTITY) {
    errors.quantity = "La quantité ne peut pas dépasser 1 000 000.";
  }
  if (parseAmount(line.unitCost) === null) {
    errors.unitCost = "Saisissez un montant, par exemple 410 ou 410,50.";
  }
  return errors;
}

function initialLines(recommendations: Recommendation[]): Record<number, Line> {
  return Object.fromEntries(
    recommendations.map((rec) => [
      rec.id,
      {
        quantity: String(rec.suggested_qty),
        unitCost: Number(rec.product.unit_price).toFixed(2).replace(".", ","),
      },
    ]),
  );
}

type Group = { supplierId: number; supplierName: string; items: Recommendation[] };

function groupBySupplier(recommendations: Recommendation[]): Group[] {
  const groups = new Map<number, Group>();
  for (const rec of recommendations) {
    const { id, name } = rec.product.supplier;
    const group = groups.get(id) ?? { supplierId: id, supplierName: name, items: [] };
    group.items.push(rec);
    groups.set(id, group);
  }
  return [...groups.values()].sort((a, b) => a.supplierName.localeCompare(b.supplierName, "fr"));
}

/** The API's message for a failed creation (409: already handled; 400: the first error). */
function failureMessage(failure: unknown): string {
  if (failure instanceof ApiError && failure.status === 400) {
    const items = failure.errors.items;
    if (Array.isArray(items) && typeof items[0] === "string") return items[0];
  }
  return messageOf(failure);
}

/**
 * Review before creating the orders: one block per supplier (the order it will become),
 * one line per recommendation with its quantity and unit cost (editable), the totals.
 * Confirming creates one order per supplier, all or nothing.
 */
export function CreateOrdersDialog({
  recommendations,
  open,
  onClose,
  onCreated,
}: {
  recommendations: Recommendation[];
  open: boolean;
  onClose: () => void;
  onCreated?: () => void;
}) {
  // The lines start from the suggestions each time the dialog opens (keyed by the caller).
  const [lines, setLines] = useState<Record<number, Line>>(() => initialLines(recommendations));
  const [showErrors, setShowErrors] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  const create = useCreateOrdersFromRecommendations();
  const groups = useMemo(() => groupBySupplier(recommendations), [recommendations]);

  const lineOf = (rec: Recommendation): Line =>
    lines[rec.id] ?? { quantity: String(rec.suggested_qty), unitCost: rec.product.unit_price };
  const totalOf = (rec: Recommendation): number => {
    const line = lineOf(rec);
    const quantity = Number(line.quantity);
    const cost = parseAmount(line.unitCost);
    return Number.isFinite(quantity) && cost !== null ? quantity * cost : 0;
  };
  const errors = Object.fromEntries(
    recommendations.map((rec) => [rec.id, lineErrors(lineOf(rec))]),
  ) as Record<number, LineErrors>;
  const invalid = Object.values(errors).some((error) => error.quantity || error.unitCost);
  const grandTotal = recommendations.reduce((sum, rec) => sum + totalOf(rec), 0);

  const update = (id: number, change: Partial<Line>) => {
    setFailure(null);
    setLines((current) => ({
      ...current,
      [id]: { ...(current[id] ?? { quantity: "", unitCost: "" }), ...change },
    }));
  };

  const close = () => {
    if (create.isPending) return;
    onClose();
  };

  const submit = async () => {
    setShowErrors(true);
    if (invalid) return;
    try {
      const result = await create.mutateAsync({
        items: recommendations.map((rec) => {
          const line = lineOf(rec);
          return {
            recommendation: rec.id,
            quantity: Number(line.quantity),
            unit_cost: (parseAmount(line.unitCost) ?? 0).toFixed(2),
          };
        }),
      });
      const orders = result.orders;
      toast.success(
        orders.length === 1 ? "1 commande créée" : `${orders.length} commandes créées`,
        {
          description: (
            <span className="flex flex-wrap gap-x-2">
              {orders.map((order) => (
                <Link
                  key={order.id}
                  href={`/commandes/${order.id}`}
                  className="font-mono font-semibold text-link underline underline-offset-2"
                >
                  {order.number}
                </Link>
              ))}
            </span>
          ),
        },
      );
      onCreated?.();
      onClose();
    } catch (error) {
      setFailure(failureMessage(error));
    }
  };

  return (
    <Dialog open={open} onOpenChange={(next) => (next ? null : close())}>
      <DialogContent className="gap-0 p-0 sm:max-w-2xl">
        <form
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            void submit();
          }}
          className="flex max-h-[85vh] flex-col"
        >
          <DialogHeader className="border-b border-border p-6 pb-4">
            <DialogTitle>
              {groups.length === 1
                ? `Créer la commande chez ${groups[0]?.supplierName ?? ""}`
                : `Créer ${groups.length} commandes`}
            </DialogTitle>
            <DialogDescription>
              {countLabel(recommendations.length, "recommandation", "", true)} :{" "}
              {groups.length === 1
                ? "une commande en attente avec une ligne par produit."
                : "une commande en attente par fournisseur, une ligne par produit."}{" "}
              Livraison prévue selon le délai de chaque fournisseur.
            </DialogDescription>
          </DialogHeader>
          <div className="flex-1 space-y-5 overflow-y-auto px-6 py-5">
            <FormAlert message={failure} />
            <div
              aria-hidden
              className="grid grid-cols-[minmax(0,1fr)_6.5rem_7.5rem_7.5rem] gap-3 px-4 text-xs font-medium text-muted-foreground"
            >
              <span>Produit</span>
              <span className="text-right">Quantité</span>
              <span className="text-right">Coût unitaire</span>
              <span className="text-right">Total</span>
            </div>
            {groups.map((group) => {
              const total = group.items.reduce((sum, rec) => sum + totalOf(rec), 0);
              return (
                <section
                  key={group.supplierId}
                  aria-label={`Commande ${group.supplierName}`}
                  className="rounded-lg border border-border"
                >
                  <header className="flex items-baseline justify-between gap-3 border-b border-border bg-muted/60 px-4 py-2.5">
                    <h3 className="truncate text-sm font-semibold">{group.supplierName}</h3>
                    <span className="shrink-0 text-xs text-muted-foreground">
                      {countLabel(group.items.length, "ligne", "", true)}
                    </span>
                  </header>
                  <ul className="divide-y divide-border">
                    {group.items.map((rec) => {
                      const line = lineOf(rec);
                      const error = showErrors ? errors[rec.id] : undefined;
                      const qtyId = `qty-${rec.id}`;
                      const costId = `cost-${rec.id}`;
                      return (
                        <li
                          key={rec.id}
                          className="grid grid-cols-[minmax(0,1fr)_6.5rem_7.5rem_7.5rem] items-start gap-3 px-4 py-3"
                        >
                          <div className="min-w-0 pt-1.5 leading-tight">
                            <p className="truncate text-sm font-medium" title={rec.product.name}>
                              {rec.product.name}
                            </p>
                            <p className="text-xs text-muted-foreground tabular-nums">
                              Suggéré : {formatQuantity(rec.suggested_qty)}
                            </p>
                          </div>
                          <div>
                            <label htmlFor={qtyId} className="sr-only">
                              Quantité de {rec.product.name}
                            </label>
                            <Input
                              id={qtyId}
                              inputMode="numeric"
                              value={line.quantity}
                              onChange={(event) => update(rec.id, { quantity: event.target.value })}
                              aria-invalid={error?.quantity ? true : undefined}
                              aria-describedby={error?.quantity ? `${qtyId}-error` : undefined}
                              className="text-right tabular-nums"
                            />
                            {error?.quantity ? (
                              <p id={`${qtyId}-error`} className="mt-1 text-xs text-destructive">
                                {error.quantity}
                              </p>
                            ) : null}
                          </div>
                          <div>
                            <label htmlFor={costId} className="sr-only">
                              Coût unitaire de {rec.product.name}
                            </label>
                            <Input
                              id={costId}
                              inputMode="decimal"
                              value={line.unitCost}
                              onChange={(event) => update(rec.id, { unitCost: event.target.value })}
                              aria-invalid={error?.unitCost ? true : undefined}
                              aria-describedby={error?.unitCost ? `${costId}-error` : undefined}
                              className="text-right tabular-nums"
                            />
                            {error?.unitCost ? (
                              <p id={`${costId}-error`} className="mt-1 text-xs text-destructive">
                                {error.unitCost}
                              </p>
                            ) : null}
                          </div>
                          <p
                            data-numeric
                            className="pt-2 text-right text-sm font-medium tabular-nums"
                          >
                            {formatCurrency(totalOf(rec))}
                          </p>
                        </li>
                      );
                    })}
                  </ul>
                  <footer className="flex items-baseline justify-between gap-3 border-t border-border px-4 py-2.5 text-sm">
                    <span className="text-muted-foreground">Total de la commande</span>
                    <span data-numeric className="font-semibold tabular-nums">
                      {formatCurrency(total)}
                    </span>
                  </footer>
                </section>
              );
            })}
          </div>
          <DialogFooter className="items-center border-t border-border p-6 pt-4 sm:justify-between">
            <p className="text-sm">
              Total{" "}
              <span data-numeric className="font-bold tabular-nums">
                {formatCurrency(grandTotal)}
              </span>
            </p>
            <div className="flex gap-2">
              <Button type="button" variant="outline" onClick={close} disabled={create.isPending}>
                Annuler
              </Button>
              <Button type="submit" disabled={create.isPending}>
                {create.isPending ? <Loader2 className="animate-spin" aria-hidden /> : null}
                {groups.length === 1 ? "Créer la commande" : `Créer les ${groups.length} commandes`}
              </Button>
            </div>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/**
 * « Créer la commande » from somewhere that only knows the recommendation's id (an alert):
 * loads it, then opens the same review with one line.
 */
export function CreateOrderFromRecommendation({
  id,
  onClose,
}: {
  id: number | null;
  onClose: () => void;
}) {
  const query = useRecommendation(id);
  const failed = query.isError;
  useEffect(() => {
    if (!failed) return;
    toast.error("Commande impossible", { description: messageOf(query.error) });
    onClose();
  }, [failed, query.error, onClose]);
  if (id === null || !query.data) return null;
  return <CreateOrdersDialog key={id} recommendations={[query.data]} open onClose={onClose} />;
}
