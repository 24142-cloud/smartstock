"use client";

import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import {
  AnomalyMovementsChart,
  type MovementBar,
} from "@/components/charts/anomaly-movements-chart";
import { GroupedList, GroupedListItem } from "@/components/grouped-list";
import { PageHeader } from "@/components/page-header";
import { ErrorPage } from "@/components/states/error-page";
import { ErrorState } from "@/components/states/error-state";
import { OnPage, RiskBadge, StatusBadge } from "@/components/status-badge";
import { Term } from "@/components/term";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, FieldError, FieldLabel } from "@/components/ui/field";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import {
  MOVEMENT_TYPES,
  OUT_REASONS,
  useProductMovements,
  type Movement,
} from "@/features/movements/api";
import { useIdParam } from "@/hooks/use-id-param";
import { ApiError, messageOf } from "@/lib/api/client";
import { formatDateTime, formatQuantity } from "@/lib/format";

import { useAnomaly, useReviewAnomaly, type AnomalyDetail, type ReviewStatus } from "./api";
import {
  ANOMALY_KINDS,
  FACTOR_SOURCES,
  SCORE_EXPLANATION,
  STATUS_TONE,
  ScoreBar,
  factorValue,
} from "./labels";

/** Days of movements shown on each side of the anomaly. */
const WINDOW_DAYS = 10;
const MAX_MOVEMENTS = 100;

const VERDICTS: { value: ReviewStatus; label: string; description: string; action: string }[] = [
  {
    value: "CONFIRMED",
    label: "Confirmée",
    description: "Une vraie erreur, une perte ou un vol : à corriger ou à suivre.",
    action: "Marquer comme confirmée",
  },
  {
    value: "JUSTIFIED",
    label: "Justifiée",
    description: "Une raison connue l'explique (inventaire, grosse commande, livraison tardive).",
    action: "Marquer comme justifiée",
  },
  {
    value: "FALSE_POSITIVE",
    label: "Fausse alerte",
    description: "Le mouvement est normal : il ne sera plus signalé pour ce motif.",
    action: "Marquer comme fausse alerte",
  },
];

const units = (count: number) => `${formatQuantity(count)} ${count > 1 ? "unités" : "unité"}`;

function signedDelta(movement: Pick<Movement, "movement_type" | "quantity">): number {
  if (movement.movement_type === "OUT") return -movement.quantity;
  return movement.quantity;
}

function movementLabel(movement: Pick<Movement, "movement_type" | "reason">): string {
  const type = MOVEMENT_TYPES[movement.movement_type];
  return movement.movement_type === "OUT" && movement.reason
    ? `${type} · ${OUT_REASONS[movement.reason]}`
    : type;
}

function dayOffset(iso: string, days: number): string {
  const date = new Date(iso);
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}

export function AnomalyDetailSkeleton() {
  return (
    <div className="flex flex-col gap-6" aria-busy="true">
      <div className="space-y-3">
        <Skeleton className="h-4 w-40" />
        <Skeleton className="h-10 w-80" />
        <Skeleton className="h-5 w-96" />
      </div>
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="flex flex-col gap-6">
          <Skeleton className="h-32 rounded-xl" />
          <Skeleton className="h-72 rounded-xl" />
        </div>
        <Skeleton className="h-96 rounded-xl" />
      </div>
    </div>
  );
}

/** The product's movements around the anomaly, its own in coral. */
function RecentMovementsCard({ anomaly }: { anomaly: AnomalyDetail }) {
  const center = anomaly.occurred_at;
  const query = useProductMovements(anomaly.product.id, {
    date_from: dayOffset(center, -WINDOW_DAYS),
    date_to: dayOffset(center, WINDOW_DAYS),
    ordering: "occurred_at",
    page: 1,
    page_size: MAX_MOVEMENTS,
  });
  const flagged = new Set<number>([
    ...(anomaly.movement ? [anomaly.movement.id] : []),
    ...anomaly.related_movements.map((movement) => movement.id),
  ]);
  const bars: MovementBar[] = (query.data?.results ?? []).map((movement) => ({
    id: movement.id,
    occurredAt: movement.occurred_at,
    delta: signedDelta(movement),
    label: movementLabel(movement),
    highlighted: flagged.has(movement.id),
  }));
  const summary = `${bars.length} mouvements du produit du ${formatDateTime(
    `${dayOffset(center, -WINDOW_DAYS)}T12:00:00Z`,
  ).slice(0, 10)} au ${formatDateTime(`${dayOffset(center, WINDOW_DAYS)}T12:00:00Z`).slice(
    0,
    10,
  )}, dont ${bars.filter((bar) => bar.highlighted).length} concernés par l'anomalie.`;

  return (
    <Card>
      <CardHeader>
        <CardTitle>Mouvements du produit autour de l&apos;anomalie</CardTitle>
        <p className="text-sm text-muted-foreground">
          {WINDOW_DAYS} jours avant et après, un trait par mouvement (entrées vers le haut, sorties
          vers le bas) ; en rouge, ceux de l&apos;anomalie.
        </p>
      </CardHeader>
      <CardContent>
        {query.isError ? (
          <ErrorState onRetry={() => void query.refetch()} />
        ) : query.isPending ? (
          <Skeleton className="h-[220px] w-full" />
        ) : bars.length === 0 ? (
          <p className="py-16 text-center text-sm text-muted-foreground">
            Aucun mouvement de ce produit sur cette période.
          </p>
        ) : (
          <AnomalyMovementsChart bars={bars} summary={summary} />
        )}
        <p className="mt-3 text-right text-xs">
          <Link
            href={`/produits/${anomaly.product.id}?onglet=mouvements`}
            className="text-link hover:underline"
          >
            Tout l&apos;historique du produit
          </Link>
        </p>
      </CardContent>
    </Card>
  );
}

function FactorsCard({ anomaly }: { anomaly: AnomalyDetail }) {
  const factors = anomaly.contributing_factors;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Facteurs</CardTitle>
        <p className="text-sm text-muted-foreground">
          Ce qui a déclenché le signalement : les règles et, quand ils ont pu être entraînés, les
          traits que les modèles jugent les plus inhabituels.
        </p>
      </CardHeader>
      <CardContent>
        {factors.length === 0 ? (
          <p className="text-sm text-muted-foreground">Aucun facteur enregistré.</p>
        ) : (
          <GroupedList tone="muted">
            {factors.map((factor, index) => (
              <GroupedListItem
                key={`${factor.source}-${factor.name}-${index}`}
                label={factor.label}
                description={FACTOR_SOURCES[factor.source]}
              >
                <span className="text-foreground tabular-nums">{factorValue(factor.value)}</span>
                {factor.threshold !== undefined && factor.threshold !== null ? (
                  <span className="text-xs tabular-nums">
                    seuil {factorValue(factor.threshold)}
                  </span>
                ) : null}
              </GroupedListItem>
            ))}
          </GroupedList>
        )}
      </CardContent>
    </Card>
  );
}

function MovementCard({ anomaly }: { anomaly: AnomalyDetail }) {
  const movement = anomaly.movement;
  const related = anomaly.related_movements;
  if (!movement && related.length === 0) {
    return (
      <GroupedList
        title="Mouvement"
        footer="Cette anomalie porte sur le stock du produit, pas sur un mouvement."
      >
        <GroupedListItem label="Produit">
          <Link href={`/produits/${anomaly.product.id}`} className="text-link hover:underline">
            {anomaly.product.name}
          </Link>
        </GroupedListItem>
        <GroupedListItem label="Référence">
          <span className="font-mono">{anomaly.product.reference}</span>
        </GroupedListItem>
      </GroupedList>
    );
  }
  if (!movement) {
    const total = related.reduce((sum, item) => sum + signedDelta(item), 0);
    return (
      <GroupedList
        title={`${related.length} mouvements concernés`}
        footer={`Variation totale : ${total > 0 ? "+" : total < 0 ? "−" : ""}${units(Math.abs(total))}.`}
      >
        {related.map((item) => (
          <GroupedListItem
            key={item.id}
            label={movementLabel(item)}
            description={`${formatDateTime(item.occurred_at)} · ${item.created_by.full_name}`}
          >
            <span className="tabular-nums">
              {signedDelta(item) > 0 ? "+" : "−"}
              {formatQuantity(Math.abs(signedDelta(item)))}
            </span>
          </GroupedListItem>
        ))}
      </GroupedList>
    );
  }
  return (
    <GroupedList title="Mouvement">
      <GroupedListItem label="Type">{movementLabel(movement)}</GroupedListItem>
      <GroupedListItem label="Quantité">
        <span className="tabular-nums">{units(Math.abs(signedDelta(movement)))}</span>
      </GroupedListItem>
      <GroupedListItem label="Stock après">
        <span className="tabular-nums">{units(movement.quantity_after)}</span>
      </GroupedListItem>
      <GroupedListItem label="Date">
        <span className="tabular-nums">{formatDateTime(movement.occurred_at)}</span>
      </GroupedListItem>
      <GroupedListItem label="Saisi par">{anomaly.user?.full_name ?? "—"}</GroupedListItem>
    </GroupedList>
  );
}

/** Status + comment. A justification or a false alarm needs a comment (the API checks). */
function ReviewForm({ anomaly }: { anomaly: AnomalyDetail }) {
  const review = useReviewAnomaly();
  const [status, setStatus] = useState<ReviewStatus | "">(
    anomaly.status === "NEW" ? "" : (anomaly.status as ReviewStatus),
  );
  const [comment, setComment] = useState(anomaly.review_comment);
  const [errors, setErrors] = useState<{ status?: string; comment?: string; form?: string }>({});
  const needsComment = status === "JUSTIFIED" || status === "FALSE_POSITIVE";
  const verdict = VERDICTS.find((entry) => entry.value === status);

  const submit = async () => {
    const next: typeof errors = {};
    if (!status) next.status = "Choisissez le résultat de la vérification.";
    if (needsComment && !comment.trim()) {
      next.comment =
        status === "JUSTIFIED"
          ? "Le commentaire est obligatoire pour une anomalie justifiée."
          : "Le commentaire est obligatoire pour une fausse alerte.";
    }
    setErrors(next);
    if (!status || Object.keys(next).length > 0) return;
    try {
      await review.mutateAsync({ id: anomaly.id, body: { status, comment: comment.trim() } });
      toast.success("Vérification enregistrée", {
        description: `${ANOMALY_KINDS[anomaly.kind].label} · ${verdict?.label ?? ""}`,
      });
    } catch (failure) {
      if (failure instanceof ApiError) {
        const field = (name: string) => {
          const value = failure.errors[name];
          return Array.isArray(value) ? String(value[0]) : undefined;
        };
        setErrors({
          status: field("status"),
          comment: field("comment"),
          form: field("status") || field("comment") ? undefined : messageOf(failure),
        });
      } else {
        setErrors({ form: messageOf(failure) });
      }
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>{anomaly.status === "NEW" ? "Vérifier l'anomalie" : "Vérification"}</CardTitle>
        {anomaly.reviewed_by && anomaly.reviewed_at ? (
          <p className="text-sm text-muted-foreground">
            {anomaly.status_display} par {anomaly.reviewed_by.full_name} le{" "}
            {formatDateTime(anomaly.reviewed_at)}. Vous pouvez la modifier.
          </p>
        ) : (
          <p className="text-sm text-muted-foreground">
            Une anomalie justifiée ou écartée ne sera plus signalée pour le même motif.
          </p>
        )}
      </CardHeader>
      <CardContent>
        <form
          noValidate
          className="grid gap-5"
          onSubmit={(event) => {
            event.preventDefault();
            void submit();
          }}
        >
          <Field data-invalid={errors.status ? true : undefined}>
            <FieldLabel id="verdict-label">Résultat</FieldLabel>
            <RadioGroup
              aria-labelledby="verdict-label"
              aria-invalid={errors.status ? true : undefined}
              value={status}
              onValueChange={(value) => {
                setStatus(value as ReviewStatus);
                setErrors({});
              }}
              className="gap-3"
            >
              {VERDICTS.map((entry) => (
                <label
                  key={entry.value}
                  htmlFor={`verdict-${entry.value}`}
                  className="flex cursor-pointer gap-3 rounded-lg bg-muted/60 p-3 has-[[data-state=checked]]:bg-muted"
                >
                  <RadioGroupItem
                    id={`verdict-${entry.value}`}
                    value={entry.value}
                    className="mt-0.5"
                  />
                  <span className="space-y-0.5">
                    <span className="block text-sm font-medium">{entry.label}</span>
                    <span className="block text-xs text-muted-foreground">{entry.description}</span>
                  </span>
                </label>
              ))}
            </RadioGroup>
            {errors.status ? <FieldError>{errors.status}</FieldError> : null}
          </Field>
          <Field data-invalid={errors.comment ? true : undefined}>
            <FieldLabel htmlFor="review-comment">
              Commentaire{needsComment ? "" : " (facultatif)"}
            </FieldLabel>
            <Textarea
              id="review-comment"
              rows={3}
              maxLength={1000}
              value={comment}
              aria-invalid={errors.comment ? true : undefined}
              aria-describedby={errors.comment ? "review-comment-error" : undefined}
              placeholder={
                status === "JUSTIFIED"
                  ? "Ex. : inventaire tournant du rayon, commande d'un client professionnel."
                  : "Ce que vous avez constaté."
              }
              onChange={(event) => {
                setComment(event.target.value);
                if (errors.comment) setErrors({ ...errors, comment: undefined });
              }}
            />
            {errors.comment ? (
              <FieldError id="review-comment-error">{errors.comment}</FieldError>
            ) : null}
          </Field>
          {errors.form ? <p className="text-sm text-destructive">{errors.form}</p> : null}
          <Button type="submit" disabled={review.isPending}>
            {review.isPending
              ? "Enregistrement…"
              : (verdict?.action ?? "Enregistrer la vérification")}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}

function AnomalyDetailContent({ anomaly }: { anomaly: AnomalyDetail }) {
  const kind = ANOMALY_KINDS[anomaly.kind];
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={kind.label}
        breadcrumbs={[
          { label: "Anomalies", href: "/anomalies" },
          { label: anomaly.product.reference },
        ]}
        description={
          <span className="inline-flex flex-wrap items-center gap-2">
            <Link
              href={`/produits/${anomaly.product.id}`}
              className="text-link underline underline-offset-2"
            >
              {anomaly.product.name}
            </Link>
            <span className="font-mono text-sm">{anomaly.product.reference}</span>
            <OnPage>
              <RiskBadge level={anomaly.risk_level} />
            </OnPage>
            <OnPage>
              <StatusBadge tone={STATUS_TONE[anomaly.status]}>{anomaly.status_display}</StatusBadge>
            </OnPage>
          </span>
        }
      />
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="flex min-w-0 flex-col gap-6">
          <Card>
            <CardContent className="space-y-4">
              <p className="text-[0.9375rem] leading-relaxed text-pretty">{anomaly.explanation}</p>
              <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-xs text-muted-foreground">
                <span className="inline-flex items-center gap-2">
                  <Term explanation={SCORE_EXPLANATION}>Score</Term>
                  <ScoreBar score={anomaly.score} level={anomaly.risk_level} />
                </span>
                <span>
                  <Term explanation={kind.rule}>Règle</Term> : {kind.label.toLowerCase()}
                </span>
                <span className="tabular-nums">
                  Détectée le {formatDateTime(anomaly.detected_at)}
                </span>
              </div>
            </CardContent>
          </Card>
          <RecentMovementsCard anomaly={anomaly} />
          <FactorsCard anomaly={anomaly} />
        </div>
        <div className="flex min-w-0 flex-col gap-6">
          <ReviewForm key={`${anomaly.id}-${anomaly.status}`} anomaly={anomaly} />
          <MovementCard anomaly={anomaly} />
        </div>
      </div>
    </div>
  );
}

export function AnomalyDetailView() {
  const anomalyId = useIdParam();
  const query = useAnomaly(anomalyId);
  if (anomalyId === null || (query.error instanceof ApiError && query.error.status === 404)) {
    return (
      <ErrorPage
        code={404}
        title="Anomalie introuvable"
        description="Cette anomalie n'existe pas. Revenez à la liste des anomalies pour la retrouver."
        action={{ label: "Voir les anomalies", href: "/anomalies" }}
      />
    );
  }
  if (query.isPending) return <AnomalyDetailSkeleton />;
  if (query.isError) {
    return (
      <div className="rounded-xl bg-card shadow-card">
        <ErrorState onRetry={() => void query.refetch()} />
      </div>
    );
  }
  return <AnomalyDetailContent anomaly={query.data} />;
}
