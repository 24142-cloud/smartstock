"use client";

import Link from "next/link";

import { GroupedList, GroupedListItem } from "@/components/grouped-list";
import { ErrorState } from "@/components/states/error-state";
import { Skeleton } from "@/components/ui/skeleton";
import { Term } from "@/components/term";
import {
  formatDate,
  formatDateTime,
  formatNumber,
  formatPercent,
  formatWholeCurrency,
} from "@/lib/format";

import { useClassifications } from "./api";
import { cellMeaning, ClassCell } from "./classes";

/** Classes kept in the product's history (one per successful classification). */
const HISTORY = 12;

/**
 * The product's ABC/XYZ class with its explanation and advice, and its class history
 * (one row per classification, newest first, changes marked).
 */
export function ProductClassification({ productId }: { productId: number }) {
  const query = useClassifications({
    product: [productId],
    all_runs: true,
    page: 1,
    page_size: HISTORY,
  });

  if (query.isError) {
    return <ErrorState className="py-10" onRetry={() => void query.refetch()} />;
  }
  if (query.isPending) {
    return (
      <div className="grid gap-6 lg:grid-cols-2" aria-hidden>
        <Skeleton className="h-64 rounded-xl" />
        <Skeleton className="h-64 rounded-xl" />
      </div>
    );
  }
  const history = query.data.results;
  const current = history[0];
  if (!current) {
    return (
      <GroupedList title="Classification ABC/XYZ">
        <GroupedListItem
          label="Pas encore classé"
          description="Le produit sera classé à la prochaine analyse (chaque nuit, ou lancée depuis Analyses)."
        />
      </GroupedList>
    );
  }

  return (
    <div className="grid content-start gap-6 lg:grid-cols-2">
      <GroupedList
        title="Classification ABC/XYZ"
        footer={
          <>
            Période du {formatDate(current.period_start)} au {formatDate(current.period_end)} ·{" "}
            <Link href="/classification" className="text-link underline underline-offset-2">
              Voir la matrice
            </Link>
          </>
        }
      >
        <GroupedListItem
          label={
            <Term explanation={cellMeaning(current.abc_class, current.xyz_class)}>
              Classe {current.cell}
            </Term>
          }
          description={current.explanation}
        >
          <ClassCell abc={current.abc_class} xyz={current.xyz_class} />
        </GroupedListItem>
        <GroupedListItem label="Conseil de gestion" description={current.advice} />
        <GroupedListItem
          label="Valeur consommée"
          description={`${formatPercent(current.value_share)} de la valeur totale consommée.`}
        >
          <span className="tabular-nums">{formatWholeCurrency(current.consumption_value)}</span>
        </GroupedListItem>
        <GroupedListItem
          label={
            <Term explanation="Régulière, erratique (quantités variables), intermittente (semaines sans demande) ou sporadique (les deux), d'après la demande hebdomadaire.">
              Profil de demande
            </Term>
          }
        >
          {current.demand_profile_display}
        </GroupedListItem>
        <GroupedListItem label="Demande sur la période">
          <span className="tabular-nums">{formatNumber(current.demand_qty)} unités</span>
        </GroupedListItem>
      </GroupedList>
      <GroupedList
        title="Historique des classes"
        footer="Une ligne par classification réussie, la plus récente d'abord."
      >
        {history.map((row) => (
          <GroupedListItem
            key={row.id}
            label={
              <span className="tabular-nums">
                {row.run_finished_at
                  ? formatDateTime(row.run_finished_at)
                  : formatDate(row.period_end)}
              </span>
            }
            description={
              row.class_changed && row.previous_cell
                ? `Changement : ${row.previous_cell} → ${row.cell}`
                : row.previous_cell
                  ? "Classe inchangée"
                  : "Première classification"
            }
          >
            <ClassCell abc={row.abc_class} xyz={row.xyz_class} />
          </GroupedListItem>
        ))}
      </GroupedList>
    </div>
  );
}
