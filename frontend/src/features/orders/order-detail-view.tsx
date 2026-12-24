"use client";

import { Loader2, PackageCheck, Pencil, XCircle } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { GroupedList, GroupedListItem } from "@/components/grouped-list";
import { PageHeader } from "@/components/page-header";
import { ErrorPage } from "@/components/states/error-page";
import { ErrorState } from "@/components/states/error-state";
import { OnPage, OrderStatusBadge } from "@/components/status-badge";
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Field, FieldError, FieldLabel } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableFooter,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import { useIdParam } from "@/hooks/use-id-param";
import { ApiError, messageOf } from "@/lib/api/client";
import {
  formatCurrency,
  formatDate,
  formatDateTime,
  formatQuantity,
  formatWholeCurrency,
} from "@/lib/format";
import { cn } from "@/lib/utils";

import { isOpen, useCancelOrder, useOrder, type PurchaseOrderDetail } from "./api";
import { ReceptionProgress } from "./order-columns";
import { ReceiveSheet } from "./receive-sheet";

/** The shared header sticks under the top bar (page-wide lists); inside a card that
 * scrolls sideways it would slide over the first row. */
const STATIC_HEADER = "[&_th]:top-auto";

const units = (count: number) => `${formatQuantity(count)} ${count > 1 ? "unités" : "unité"}`;

export function OrderDetailSkeleton() {
  return (
    <div className="flex flex-col gap-6" aria-busy="true">
      <div className="space-y-3">
        <Skeleton className="h-4 w-40" />
        <Skeleton className="h-10 w-72" />
        <Skeleton className="h-5 w-96" />
      </div>
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <Skeleton className="h-96 rounded-xl" />
        <Skeleton className="h-96 rounded-xl" />
      </div>
    </div>
  );
}

/** « Annuler la commande »: a reason is required; what was received stays in stock. */
function CancelOrderDialog({
  order,
  open,
  onClose,
}: {
  order: PurchaseOrderDetail;
  open: boolean;
  onClose: () => void;
}) {
  const cancel = useCancelOrder();
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const remaining = order.total_qty - order.received_qty;

  const close = () => {
    if (cancel.isPending) return;
    setReason("");
    setError(null);
    onClose();
  };
  const confirm = async () => {
    if (!reason.trim()) {
      setError("Indiquez le motif de l'annulation.");
      return;
    }
    try {
      await cancel.mutateAsync({ id: order.id, reason: reason.trim() });
      toast.success("Commande annulée", {
        description: `${order.number} · ${order.supplier.name}`,
      });
      close();
    } catch (failure) {
      const message =
        failure instanceof ApiError && Array.isArray(failure.errors.reason)
          ? String(failure.errors.reason[0])
          : messageOf(failure);
      setError(message);
    }
  };

  return (
    <AlertDialog open={open} onOpenChange={(next) => (next ? null : close())}>
      <AlertDialogContent>
        <form
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            void confirm();
          }}
          className="grid gap-4"
        >
          <AlertDialogHeader>
            <AlertDialogTitle>Annuler la commande {order.number}</AlertDialogTitle>
            <AlertDialogDescription>
              {order.received_qty > 0
                ? `Les ${units(order.received_qty)} déjà reçues restent en stock ; les ${units(remaining)} restantes ne seront plus attendues.`
                : `Les ${units(remaining)} commandées chez ${order.supplier.name} ne seront plus attendues.`}{" "}
              L&apos;annulation est définitive.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <Field data-invalid={error ? true : undefined}>
            <FieldLabel htmlFor="cancel-reason">Motif de l&apos;annulation</FieldLabel>
            <Textarea
              id="cancel-reason"
              rows={3}
              value={reason}
              onChange={(event) => {
                setReason(event.target.value);
                setError(null);
              }}
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? "cancel-reason-error" : undefined}
            />
            {error ? <FieldError id="cancel-reason-error">{error}</FieldError> : null}
          </Field>
          <AlertDialogFooter>
            <AlertDialogCancel type="button" disabled={cancel.isPending}>
              Retour
            </AlertDialogCancel>
            <Button type="submit" variant="destructive" disabled={cancel.isPending}>
              {cancel.isPending ? <Loader2 className="animate-spin" aria-hidden /> : null}
              Annuler la commande
            </Button>
          </AlertDialogFooter>
        </form>
      </AlertDialogContent>
    </AlertDialog>
  );
}

function LinesCard({ order }: { order: PurchaseOrderDetail }) {
  return (
    <section
      className="overflow-hidden rounded-xl bg-card shadow-card"
      aria-labelledby="order-lines"
    >
      <h2 id="order-lines" className="px-6 pt-5 pb-3 text-headline font-bold">
        Lignes
      </h2>
      <Table className="text-table">
        <TableHeader className={STATIC_HEADER}>
          <TableRow>
            <TableHead className="pl-6">Produit</TableHead>
            <TableHead>Reçu / commandé</TableHead>
            <TableHead className="text-right">Coût unitaire</TableHead>
            <TableHead className="pr-6 text-right">Total</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {order.lines.map((line) => (
            <TableRow key={line.id}>
              <TableCell className="max-w-64 pl-6">
                <Link
                  href={`/produits/${line.product.id}`}
                  className="block truncate font-medium hover:underline"
                >
                  {line.product.name}
                </Link>
                <p className="font-mono text-xs text-muted-foreground">{line.product.reference}</p>
              </TableCell>
              <TableCell>
                <ReceptionProgress received={line.quantity_received} total={line.quantity} />
                <p className="mt-1 text-xs text-muted-foreground tabular-nums">
                  {line.remaining_qty === 0
                    ? "complète"
                    : order.status === "CANCELLED"
                      ? `${formatQuantity(line.remaining_qty)} annulées`
                      : `reste ${formatQuantity(line.remaining_qty)}`}
                </p>
              </TableCell>
              <TableCell className="text-right whitespace-nowrap tabular-nums">
                {formatCurrency(line.unit_cost)}
              </TableCell>
              <TableCell className="pr-6 text-right whitespace-nowrap tabular-nums">
                {formatCurrency(line.line_total)}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
        <TableFooter>
          <TableRow>
            <TableCell className="pl-6 font-medium">Total</TableCell>
            <TableCell className="font-medium tabular-nums">
              {formatQuantity(order.received_qty)} / {formatQuantity(order.total_qty)} reçus
            </TableCell>
            <TableCell />
            <TableCell className="pr-6 text-right font-bold whitespace-nowrap tabular-nums">
              {formatCurrency(order.total_cost)}
            </TableCell>
          </TableRow>
        </TableFooter>
      </Table>
    </section>
  );
}

function ReceptionsCard({ order }: { order: PurchaseOrderDetail }) {
  return (
    <section className="rounded-xl bg-card shadow-card" aria-labelledby="order-receptions">
      <div className="px-6 pt-5 pb-3">
        <h2 id="order-receptions" className="text-headline font-bold">
          Réceptions
        </h2>
        <p className="text-sm text-muted-foreground">
          Chaque ligne reçue est une entrée de stock, visible aussi dans les mouvements.
        </p>
      </div>
      {order.receptions.length === 0 ? (
        <p className="px-6 pb-6 text-sm text-muted-foreground">
          {order.status === "CANCELLED"
            ? "Rien n'a été reçu avant l'annulation."
            : "Aucune réception pour l'instant : « Réceptionner » enregistre ce qui arrive."}
        </p>
      ) : (
        <Table className="text-table">
          <TableHeader className={STATIC_HEADER}>
            <TableRow>
              <TableHead className="pl-6">Date</TableHead>
              <TableHead>Produit</TableHead>
              <TableHead className="text-right">Quantité</TableHead>
              <TableHead className="pr-6">Saisi par</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {order.receptions.map((movement) => (
              <TableRow key={movement.id}>
                <TableCell className="pl-6 whitespace-nowrap tabular-nums">
                  {formatDateTime(movement.occurred_at)}
                </TableCell>
                <TableCell className="max-w-64">
                  <p className="truncate">{movement.product.name}</p>
                  {movement.comment ? (
                    <p className="truncate text-xs text-muted-foreground">{movement.comment}</p>
                  ) : null}
                </TableCell>
                <TableCell className="text-right font-medium tabular-nums">
                  +{formatQuantity(movement.quantity)}
                </TableCell>
                <TableCell className="max-w-36 truncate pr-6">
                  {movement.created_by.full_name}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </section>
  );
}

function FollowUp({ order }: { order: PurchaseOrderDetail }) {
  return (
    <div className="flex flex-col gap-6">
      <GroupedList title="Suivi">
        <GroupedListItem label="Réception">
          <ReceptionProgress
            received={order.received_qty}
            total={order.total_qty}
            className="w-32"
          />
        </GroupedListItem>
        <GroupedListItem label="Commandée le">
          <span className="tabular-nums">{formatDateTime(order.ordered_at)}</span>
        </GroupedListItem>
        <GroupedListItem
          label="Livraison prévue"
          description={
            order.is_overdue ? "La date est passée : relancez le fournisseur." : undefined
          }
        >
          <span className={cn("tabular-nums", order.is_overdue && "font-medium text-destructive")}>
            {order.expected_at ? formatDate(order.expected_at) : "Non fixée"}
          </span>
        </GroupedListItem>
        {order.received_at ? (
          <GroupedListItem label="Reçue le">
            <span className="tabular-nums">{formatDateTime(order.received_at)}</span>
          </GroupedListItem>
        ) : null}
        {order.cancelled_at ? (
          <GroupedListItem label="Annulée le">
            <span className="tabular-nums">{formatDateTime(order.cancelled_at)}</span>
          </GroupedListItem>
        ) : null}
        <GroupedListItem label="Créée par">{order.created_by.full_name}</GroupedListItem>
        <GroupedListItem label="Total">
          <span className="font-medium tabular-nums">{formatWholeCurrency(order.total_cost)}</span>
        </GroupedListItem>
      </GroupedList>
      <section className="space-y-2" aria-labelledby="order-notes">
        <h3 id="order-notes" className="px-4 text-[0.8125rem] text-muted-foreground">
          Remarques
        </h3>
        <p className="rounded-xl bg-card px-4 py-3 text-sm whitespace-pre-line shadow-card">
          {order.notes || <span className="text-muted-foreground">Aucune remarque.</span>}
        </p>
      </section>
    </div>
  );
}

function OrderDetail({ order }: { order: PurchaseOrderDetail }) {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const open = isOpen(order.status);
  // « Réceptionner » in the list opens this page with its sheet (?reception=1).
  const [receiving, setReceiving] = useState(() => open && params.get("reception") === "1");
  const [cancelling, setCancelling] = useState(false);

  const setSheet = (next: boolean) => {
    setReceiving(next);
    if (!next && params.has("reception")) router.replace(pathname, { scroll: false });
  };

  const actions = open ? (
    <div className="flex flex-wrap gap-2">
      <Button variant="outline" onClick={() => setCancelling(true)}>
        <XCircle strokeWidth={1.5} aria-hidden />
        Annuler la commande
      </Button>
      {order.status === "PENDING" ? (
        <Button variant="outline" asChild>
          <Link href={`/commandes/${order.id}/modifier`}>
            <Pencil strokeWidth={1.5} aria-hidden />
            Modifier
          </Link>
        </Button>
      ) : null}
      <Button onClick={() => setSheet(true)}>
        <PackageCheck strokeWidth={1.5} aria-hidden />
        Réceptionner
      </Button>
    </div>
  ) : null;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={order.number}
        breadcrumbs={[{ label: "Commandes", href: "/commandes" }, { label: order.number }]}
        description={
          <span className="inline-flex flex-wrap items-center gap-2">
            <OnPage>
              <OrderStatusBadge status={order.status} />
            </OnPage>
            <span>
              Chez{" "}
              <Link
                href={`/fournisseurs/${order.supplier.id}`}
                className="text-link underline underline-offset-2"
              >
                {order.supplier.name}
              </Link>
              , {order.lines_count > 1 ? `${order.lines_count} lignes` : "1 ligne"} pour{" "}
              {formatWholeCurrency(order.total_cost)}.
            </span>
          </span>
        }
        actions={actions}
      />
      <div className="grid content-start gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="flex min-w-0 flex-col gap-6">
          <LinesCard order={order} />
          <ReceptionsCard order={order} />
        </div>
        <FollowUp order={order} />
      </div>
      {open ? <ReceiveSheet order={order} open={receiving} onOpenChange={setSheet} /> : null}
      {open ? (
        <CancelOrderDialog order={order} open={cancelling} onClose={() => setCancelling(false)} />
      ) : null}
    </div>
  );
}

export function OrderDetailView() {
  const orderId = useIdParam();
  const query = useOrder(orderId);
  if (orderId === null || (query.error instanceof ApiError && query.error.status === 404)) {
    return (
      <ErrorPage
        code={404}
        title="Commande introuvable"
        description="Cette commande n'existe pas. Revenez à la liste des commandes pour la retrouver."
        action={{ label: "Voir les commandes", href: "/commandes" }}
      />
    );
  }
  if (query.isPending) return <OrderDetailSkeleton />;
  if (query.isError) {
    return (
      <div className="rounded-xl bg-card shadow-card">
        <ErrorState onRetry={() => void query.refetch()} />
      </div>
    );
  }
  return <OrderDetail order={query.data} />;
}
