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

import { isActive, useRun, type AnalyticsRun } from "./api";
import { formatDuration, RunStatusBadge, triggeredByLabel } from "./runs";

/** Where the results of a module are shown. */
const RESULT_PAGES: Partial<Record<string, { href: string; label: string }>> = {
  ABC_XYZ: { href: "/classification", label: "Voir la classification" },
  FORECAST: { href: "/previsions", label: "Voir les prévisions" },
  REPLENISHMENT: { href: "/reapprovisionnement", label: "Voir les recommandations" },
  ANOMALIES: { href: "/anomalies", label: "Voir les anomalies" },
};

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex gap-4 py-2.5">
      <dt className="w-28 shrink-0 text-foreground/70">{label}</dt>
      <dd className="min-w-0 flex-1 break-words">{children}</dd>
    </div>
  );
}

function Steps({ run }: { run: AnalyticsRun }) {
  const steps = run.steps.length > 0 ? run.steps : null;
  if (!steps) return null;
  return (
    <section className="flex flex-col gap-3">
      <h3 className="text-sm font-bold">Étapes</h3>
      <ol className="divide-y divide-border overflow-hidden rounded-lg border border-border">
        {steps.map((step) => {
          const page = RESULT_PAGES[step.module];
          return (
            <li key={step.id} className="flex flex-col gap-1 px-3 py-2.5 text-sm">
              <div className="flex items-center justify-between gap-3">
                <span className="font-medium">{step.module_display}</span>
                <span className="flex items-center gap-2">
                  <span className="text-xs text-muted-foreground tabular-nums">
                    {formatDuration(step.duration_seconds)}
                  </span>
                  <RunStatusBadge status={step.status} />
                </span>
              </div>
              {step.summary_text ? (
                <p className="text-xs text-muted-foreground">{step.summary_text}</p>
              ) : null}
              {page && step.status === "SUCCESS" ? (
                <Link
                  href={page.href}
                  className="text-xs font-semibold text-link underline-offset-4 hover:underline"
                >
                  {page.label}
                </Link>
              ) : null}
            </li>
          );
        })}
      </ol>
    </section>
  );
}

function Details({ run }: { run: AnalyticsRun }) {
  const page = RESULT_PAGES[run.module];
  return (
    <div className="flex flex-col gap-6">
      <dl className="divide-y divide-border rounded-lg bg-muted px-4 text-sm">
        <Fact label="Statut">
          <RunStatusBadge status={run.status} />
        </Fact>
        <Fact label="Lancée par">{triggeredByLabel(run)}</Fact>
        <Fact label="Mise en file">
          <span className="tabular-nums">{formatDateTime(run.created_at)}</span>
        </Fact>
        <Fact label="Terminée">
          <span className="tabular-nums">
            {run.finished_at ? formatDateTime(run.finished_at) : EMPTY}
          </span>
        </Fact>
        <Fact label="Durée">
          <span className="tabular-nums">
            {isActive(run) ? "En cours…" : formatDuration(run.duration_seconds)}
          </span>
        </Fact>
      </dl>
      {run.status === "FAILED" && run.error ? (
        <p role="alert" className="rounded-lg bg-destructive/10 px-4 py-3 text-sm text-destructive">
          {run.error}
        </p>
      ) : null}
      {run.explanations.length > 0 ? (
        <section className="flex flex-col gap-3">
          <h3 className="text-sm font-bold">Résultats</h3>
          <ul className="space-y-1.5 text-sm leading-snug">
            {run.explanations.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
          {page && run.status === "SUCCESS" ? (
            <Link
              href={page.href}
              className="text-sm font-semibold text-link underline-offset-4 hover:underline"
            >
              {page.label}
            </Link>
          ) : null}
        </section>
      ) : null}
      <Steps run={run} />
    </div>
  );
}

/** The side sheet of one run: status (followed live), steps, results or error. */
export function RunSheet({ id, onClose }: { id: number | null; onClose: () => void }) {
  const query = useRun(id);
  const run = query.data;
  return (
    <Sheet open={id !== null} onOpenChange={(open) => (open ? undefined : onClose())}>
      <SheetContent className="w-full gap-0 sm:max-w-lg">
        <SheetHeader className="border-b border-border p-5">
          <SheetTitle className="text-base">
            {run ? `${run.module_display} · n° ${run.id}` : "Analyse"}
          </SheetTitle>
          <SheetDescription>
            {run ? run.summary_text || run.status_display : "Chargement de l'analyse…"}
          </SheetDescription>
        </SheetHeader>
        <div
          className="flex-1 overflow-y-auto p-5 outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset"
          tabIndex={0}
          role="region"
          aria-label="Détail de l'analyse"
        >
          {query.isPending && id !== null ? (
            <div className="flex flex-col gap-3" aria-busy="true">
              <Skeleton className="h-52 rounded-xl" />
              <Skeleton className="h-6 w-32" />
              <Skeleton className="h-28 rounded-lg" />
            </div>
          ) : query.isError ? (
            <ErrorState onRetry={() => void query.refetch()} />
          ) : run ? (
            <Details run={run} />
          ) : null}
        </div>
      </SheetContent>
    </Sheet>
  );
}
