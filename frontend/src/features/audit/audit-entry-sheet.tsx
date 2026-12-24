"use client";

import Link from "next/link";

import { ErrorState } from "@/components/states/error-state";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { EMPTY, formatDateTime } from "@/lib/format";

import { useAuditEntry, type AuditEntryDetail } from "./api";

/** Pages that show an object of the journal, by `target_type`. */
const TARGET_PAGES: Record<string, string> = {
  "catalog.product": "/produits",
  "catalog.supplier": "/fournisseurs",
  "inventory.purchaseorder": "/commandes",
};

/** The page of the object, when it has one (a movement opens its product's history). */
export function targetHref(entry: Pick<AuditEntryDetail, "target_type" | "target_id">) {
  const base = TARGET_PAGES[entry.target_type];
  return base && entry.target_id !== null ? `${base}/${entry.target_id}` : null;
}

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex gap-4 py-2.5">
      <dt className="w-24 shrink-0 text-foreground/70">{label}</dt>
      <dd className="min-w-0 flex-1 break-words">{children}</dd>
    </div>
  );
}

function Changes({ entry }: { entry: AuditEntryDetail }) {
  if (entry.change_rows.length === 0) {
    return (
      <p className="rounded-lg bg-muted px-4 py-3 text-sm text-foreground/70">
        Aucune valeur enregistrée pour cette action.
      </p>
    );
  }
  // A creation has no « before »: the column is shown only when one value existed.
  const hasBefore = entry.change_rows.some((row) => row.before !== null && row.before !== EMPTY);
  return (
    <div className="overflow-hidden rounded-lg border border-border">
      <table className="w-full border-collapse text-table">
        <caption className="sr-only">Valeurs avant et après l&apos;action</caption>
        <thead className="bg-muted">
          <tr>
            <th scope="col" className="h-9 w-[30%] px-3 text-left text-xs font-semibold">
              Champ
            </th>
            {hasBefore ? (
              <th scope="col" className="h-9 px-3 text-left text-xs font-semibold">
                Avant
              </th>
            ) : null}
            <th scope="col" className="h-9 px-3 text-left text-xs font-semibold">
              {hasBefore ? "Après" : "Valeur"}
            </th>
          </tr>
        </thead>
        <tbody>
          {entry.change_rows.map((row) => (
            <tr key={row.field} className="border-t border-border align-top">
              <th scope="row" className="px-3 py-2.5 text-left font-medium">
                {row.label}
              </th>
              {hasBefore ? (
                <td className="px-3 py-2.5 break-words whitespace-pre-wrap text-muted-foreground">
                  {row.before ?? EMPTY}
                </td>
              ) : null}
              <td className="px-3 py-2.5 break-words whitespace-pre-wrap">{row.after}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Details({ entry }: { entry: AuditEntryDetail }) {
  const href = targetHref(entry);
  return (
    <div className="flex flex-col gap-6">
      <dl className="divide-y divide-border rounded-lg bg-muted px-4 text-sm">
        <Fact label="Date">
          <span className="tabular-nums">{formatDateTime(entry.created_at)}</span>
        </Fact>
        <Fact label="Auteur">{entry.actor?.full_name ?? "Système"}</Fact>
        <Fact label="Objet">
          {href ? (
            <Link href={href} className="font-medium text-link underline-offset-4 hover:underline">
              {entry.target_repr}
            </Link>
          ) : (
            entry.target_repr || EMPTY
          )}
        </Fact>
        <Fact label="Adresse IP">
          <span className="font-mono text-xs">{entry.ip ?? EMPTY}</span>
        </Fact>
      </dl>
      <section className="flex flex-col gap-3">
        <h3 className="text-sm font-bold">Changements</h3>
        <Changes entry={entry} />
      </section>
    </div>
  );
}

/** The side sheet of one journal entry: who, what, when, and the before / after values. */
export function AuditEntrySheet({ id, onClose }: { id: number | null; onClose: () => void }) {
  const query = useAuditEntry(id);
  const entry = query.data;
  return (
    <Sheet open={id !== null} onOpenChange={(open) => (open ? undefined : onClose())}>
      <SheetContent className="w-full gap-0 sm:max-w-lg">
        <SheetHeader className="border-b border-border p-5">
          <SheetTitle className="text-base">
            {entry ? entry.action_display : "Entrée du journal"}
          </SheetTitle>
          <SheetDescription>
            {entry
              ? `${entry.target_type_display}${entry.target_repr ? ` · ${entry.target_repr}` : ""}`
              : "Chargement de l'entrée…"}
          </SheetDescription>
        </SheetHeader>
        {/* Focusable, so a long entry can be scrolled with the keyboard. */}
        <div
          className="flex-1 overflow-y-auto p-5 outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset"
          tabIndex={0}
          role="region"
          aria-label="Détail de l'entrée"
        >
          {query.isPending ? (
            <div className="flex flex-col gap-3" aria-busy="true">
              <Skeleton className="h-44 rounded-xl" />
              <Skeleton className="h-6 w-32" />
              <Skeleton className="h-40 rounded-lg" />
            </div>
          ) : query.isError ? (
            <ErrorState onRetry={() => void query.refetch()} />
          ) : entry ? (
            <Details entry={entry} />
          ) : null}
        </div>
      </SheetContent>
    </Sheet>
  );
}
