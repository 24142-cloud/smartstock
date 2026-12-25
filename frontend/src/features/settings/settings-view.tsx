"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Controller, useForm, type Path } from "react-hook-form";
import { toast } from "sonner";

import { FormAlert } from "@/components/form-alert";
import { GroupedField } from "@/components/grouped-field";
import { GroupedList, GroupedListItem } from "@/components/grouped-list";
import { PageHeader } from "@/components/page-header";
import { ErrorState } from "@/components/states/error-state";
import { TimeField } from "@/components/time-field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { analyticsKeys } from "@/features/analytics/api";
import { api, unwrap } from "@/lib/api/client";
import { applyApiErrors } from "@/lib/api/form-errors";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

import {
  NUMERIC_FIELDS,
  settingsSchema,
  toFormValues,
  toPatch,
  type SettingsPatch,
  type SettingsValues,
  type SystemSettings,
} from "./schemas";

export const settingsKeys = { all: ["settings"] as const };

function useSystemSettings() {
  return useQuery({
    queryKey: settingsKeys.all,
    queryFn: async ({ signal }) => unwrap(await api.GET("/api/v1/settings/", { signal })),
  });
}

function useUpdateSettings() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (body: SettingsPatch) =>
      unwrap(await api.PATCH("/api/v1/settings/", { body })),
    onSuccess: (data) => {
      client.setQueryData(settingsKeys.all, data);
      // The next runs read their default parameters from the settings.
      return client.invalidateQueries({ queryKey: analyticsKeys.all });
    },
  });
}

const WEEKDAYS = [
  { value: 1, short: "Lun", label: "Lundi" },
  { value: 2, short: "Mar", label: "Mardi" },
  { value: 3, short: "Mer", label: "Mercredi" },
  { value: 4, short: "Jeu", label: "Jeudi" },
  { value: 5, short: "Ven", label: "Vendredi" },
  { value: 6, short: "Sam", label: "Samedi" },
  { value: 7, short: "Dim", label: "Dimanche" },
];

/** Every field of the form, as the API names it (for its error messages). */
const API_FIELDS = Object.fromEntries(
  [
    ...Object.keys(NUMERIC_FIELDS),
    "company_name",
    "currency",
    "working_days",
    "working_hours_start",
    "working_hours_end",
    "nightly_analytics_enabled",
  ].map((name) => [name, name as Path<SettingsValues>]),
);

/** A text input with its unit at the end (« % », « MRU », « mois »). */
function UnitInput({
  unit,
  className,
  ...props
}: React.ComponentProps<typeof Input> & { unit?: string }) {
  return (
    <div className="relative">
      <Input
        inputMode="decimal"
        autoComplete="off"
        {...props}
        className={cn("text-right tabular-nums", unit && "pr-16", className)}
      />
      {unit ? (
        <span
          aria-hidden
          className="pointer-events-none absolute inset-y-0 right-3 flex items-center text-xs text-muted-foreground"
        >
          {unit}
        </span>
      ) : null}
    </div>
  );
}

export function SettingsSkeleton() {
  return (
    <div className="flex flex-col gap-6" aria-busy="true">
      <div className="space-y-3">
        <Skeleton className="h-10 w-56" />
        <Skeleton className="h-5 w-96" />
      </div>
      {Array.from({ length: 4 }, (_, index) => (
        <Skeleton key={index} className="h-48 rounded-xl" />
      ))}
    </div>
  );
}

function SettingsForm({ settings }: { settings: SystemSettings }) {
  const update = useUpdateSettings();
  const [formError, setFormError] = useState<string | null>(null);
  const { register, control, handleSubmit, formState, setError, reset } = useForm<SettingsValues>({
    resolver: zodResolver(settingsSchema),
    defaultValues: toFormValues(settings),
  });
  const { errors, isSubmitting, isDirty, dirtyFields } = formState;

  const submit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      const saved = await update.mutateAsync(toPatch(values, dirtyFields));
      reset(toFormValues(saved));
      toast.success("Paramètres enregistrés", {
        description: "Ils s'appliquent dès la prochaine analyse.",
      });
    } catch (error) {
      setFormError(applyApiErrors(error, setError, API_FIELDS));
    }
  });

  /** A numeric row: label, explanation, the input with its unit, the error under it. */
  const numeric = (
    name: keyof typeof NUMERIC_FIELDS,
    label: string,
    description: string,
    unit?: string,
  ) => (
    <GroupedField label={label} description={description} error={errors[name]?.message}>
      {(controlProps) => <UnitInput {...controlProps} {...register(name)} unit={unit} />}
    </GroupedField>
  );

  return (
    <form method="post" noValidate onSubmit={submit} className="flex flex-col gap-8 pb-4">
      <FormAlert message={formError} />

      <GroupedList title="Entreprise" footer="Le nom figure en tête des rapports PDF et Excel.">
        <GroupedField label="Nom de l'entreprise" error={errors.company_name?.message}>
          {(controlProps) => <Input {...controlProps} {...register("company_name")} />}
        </GroupedField>
        <GroupedField
          label="Devise"
          description="Code à 3 lettres affiché après les montants."
          error={errors.currency?.message}
        >
          {(controlProps) => (
            <Input
              {...controlProps}
              {...register("currency")}
              maxLength={3}
              className="uppercase"
            />
          )}
        </GroupedField>
        <GroupedListItem
          label="Fuseau horaire"
          description="Les dates et les heures ouvrées sont lues dans ce fuseau."
        >
          Africa/Nouakchott
        </GroupedListItem>
      </GroupedList>

      <GroupedList
        title="Stock et alertes"
        footer="Le seuil d'alerte « stock faible » se règle produit par produit, sur sa fiche. Le taux de service fixe le stock de sécurité des recommandations de chaque classe."
      >
        {numeric(
          "service_level_a",
          "Taux de service, classe A",
          "Probabilité visée de ne pas manquer de stock pendant un délai de livraison.",
          "%",
        )}
        {numeric("service_level_b", "Taux de service, classe B", "Entre 50 et 99,9 %.", "%")}
        {numeric("service_level_c", "Taux de service, classe C", "Entre 50 et 99,9 %.", "%")}
      </GroupedList>

      <GroupedList
        title="Jours ouvrés"
        footer="Un mouvement saisi un autre jour ou à une autre heure est signalé « hors heures ouvrées » par la détection d'anomalies."
      >
        <GroupedListItem label="Jours travaillés" className="items-start">
          <Controller
            control={control}
            name="working_days"
            render={({ field }) => (
              <div className="flex w-72 max-w-full flex-col gap-1">
                <div
                  role="group"
                  aria-label="Jours travaillés"
                  className="flex flex-wrap justify-end gap-1.5"
                >
                  {WEEKDAYS.map((day) => {
                    const checked = field.value.includes(day.value);
                    return (
                      <button
                        key={day.value}
                        type="button"
                        aria-pressed={checked}
                        onClick={() =>
                          field.onChange(
                            checked
                              ? field.value.filter((value) => value !== day.value)
                              : [...field.value, day.value].sort(),
                          )
                        }
                        className={cn(
                          "h-8 min-w-11 rounded-full px-2.5 text-xs font-medium transition-colors outline-none focus-visible:ring-2 focus-visible:ring-ring",
                          checked
                            ? "bg-primary text-primary-foreground"
                            : "bg-muted text-foreground/70 hover:text-foreground",
                        )}
                      >
                        <span aria-hidden>{day.short}</span>
                        <span className="sr-only">{day.label}</span>
                      </button>
                    );
                  })}
                </div>
                {errors.working_days ? (
                  <p className="text-right text-xs text-destructive">
                    {errors.working_days.message}
                  </p>
                ) : null}
              </div>
            )}
          />
        </GroupedListItem>
        <GroupedField
          label="Début de journée"
          description="Format 24 h, par exemple 08:00."
          error={errors.working_hours_start?.message}
        >
          {(controlProps) => (
            <Controller
              control={control}
              name="working_hours_start"
              render={({ field }) => (
                <TimeField
                  {...controlProps}
                  ref={field.ref}
                  name={field.name}
                  value={field.value}
                  onValueChange={field.onChange}
                  onBlur={field.onBlur}
                  className="text-right"
                />
              )}
            />
          )}
        </GroupedField>
        <GroupedField
          label="Fin de journée"
          description="Exclue : un mouvement à 18:00 est hors heures."
          error={errors.working_hours_end?.message}
        >
          {(controlProps) => (
            <Controller
              control={control}
              name="working_hours_end"
              render={({ field }) => (
                <TimeField
                  {...controlProps}
                  ref={field.ref}
                  name={field.name}
                  value={field.value}
                  onValueChange={field.onChange}
                  onBlur={field.onBlur}
                  className="text-right"
                />
              )}
            />
          )}
        </GroupedField>
      </GroupedList>

      <GroupedList
        title="Classification ABC/XYZ"
        footer={
          <>
            Les nouveaux seuils s&apos;appliquent à la prochaine classification :{" "}
            <Link href="/analyses" className="text-link underline underline-offset-2">
              lancer une analyse
            </Link>{" "}
            pour les voir tout de suite.
          </>
        }
      >
        {numeric(
          "abc_threshold_a",
          "Seuil de la classe A",
          "Les produits qui font ensemble cette part de la valeur consommée sont en A.",
          "%",
        )}
        {numeric(
          "abc_threshold_b",
          "Seuil de la classe B",
          "Jusqu'à cette part cumulée, les produits suivants sont en B ; les autres en C.",
          "%",
        )}
        {numeric(
          "xyz_threshold_x",
          "Seuil de la classe X",
          "Coefficient de variation mensuel jusqu'auquel la demande est régulière (X).",
          "CV",
        )}
        {numeric(
          "xyz_threshold_y",
          "Seuil de la classe Y",
          "Au-delà, la demande est très irrégulière (Z) ; entre les deux, variable (Y).",
          "CV",
        )}
        {numeric(
          "classification_months",
          "Période analysée",
          "Derniers mois complets pris en compte, de 3 à 36.",
          "mois",
        )}
      </GroupedList>

      <GroupedList title="Prévisions">
        {numeric(
          "forecast_horizon_weeks",
          "Horizon de prévision",
          "Nombre de semaines prévues à partir de la semaine prochaine, de 1 à 12.",
          "semaines",
        )}
      </GroupedList>

      <GroupedList
        title="Réapprovisionnement"
        footer="Le coût de passation et le taux de possession déterminent la quantité économique de commande (EOQ)."
      >
        {numeric(
          "ordering_cost",
          "Coût de passation",
          "Coût fixe d'une commande (préparation, transport, réception).",
          "MRU",
        )}
        {numeric(
          "holding_cost_rate",
          "Taux de possession",
          "Coût annuel de stockage, en part de la valeur du stock.",
          "% / an",
        )}
        {numeric(
          "purchase_budget",
          "Budget d'achat",
          "Facultatif : les commandes du jour qui le dépassent sont signalées.",
          "MRU",
        )}
        {numeric(
          "simulation_months",
          "Période simulée",
          "Mois rejoués pour comparer la politique recommandée au seuil actuel, de 1 à 18.",
          "mois",
        )}
      </GroupedList>

      <GroupedList
        title="Anomalies"
        footer="Score d'ensemble = poids des règles × règle déclenchée + poids d'IsolationForest × son score + poids de LOF × son score, entre 0 et 1."
      >
        {numeric(
          "anomaly_zscore_threshold",
          "Seuil du score robuste",
          "Une sortie ou une perte au-delà de ce score (médiane et écart absolu médian) est signalée.",
        )}
        {numeric(
          "anomaly_burst_count",
          "Mouvements d'une rafale",
          "Nombre de mouvements d'un même produit par une même personne.",
          "mouvements",
        )}
        {numeric(
          "anomaly_burst_window_minutes",
          "Fenêtre d'une rafale",
          "Durée dans laquelle ces mouvements forment une rafale.",
          "min",
        )}
        {numeric(
          "anomaly_medium_threshold",
          "Seuil de risque moyen",
          "Score à partir duquel une anomalie est de risque moyen.",
        )}
        {numeric(
          "anomaly_high_threshold",
          "Seuil de risque élevé",
          "Score à partir duquel une anomalie est de risque élevé (et sonne la cloche).",
        )}
        {numeric("ensemble_weight_rules", "Poids des règles", "Les trois poids font 100 %.", "%")}
        {numeric(
          "ensemble_weight_iforest",
          "Poids d'IsolationForest",
          "Modèle qui isole les mouvements atypiques.",
          "%",
        )}
        {numeric(
          "ensemble_weight_lof",
          "Poids de LOF",
          "Local Outlier Factor : compare chaque mouvement à ses voisins.",
          "%",
        )}
        {numeric(
          "iforest_contamination",
          "Part attendue d'anomalies",
          "Part des mouvements passés considérée comme inhabituelle par les modèles.",
          "%",
        )}
      </GroupedList>

      <GroupedList
        title="Analyse nocturne"
        footer="Classification, prévisions, réapprovisionnement puis détection d'anomalies, chaque nuit à 02:00. Une analyse peut toujours être lancée à la main depuis la page Analyses."
      >
        <GroupedListItem
          label="Analyser chaque nuit"
          description="Garde les recommandations et les anomalies à jour sans intervention."
          controlId="nightly-analytics"
        >
          <Controller
            control={control}
            name="nightly_analytics_enabled"
            render={({ field }) => (
              <Switch
                id="nightly-analytics"
                checked={field.value}
                onCheckedChange={field.onChange}
              />
            )}
          />
        </GroupedListItem>
      </GroupedList>

      {isDirty ? (
        <div className="sticky bottom-4 z-10 flex items-center justify-end gap-3 rounded-full bg-card p-2 pl-5 shadow-popover">
          <p className="mr-auto text-sm text-muted-foreground">Modifications non enregistrées</p>
          <Button
            type="button"
            variant="ghost"
            disabled={isSubmitting}
            onClick={() => {
              reset(toFormValues(settings));
              setFormError(null);
            }}
          >
            Annuler
          </Button>
          <Button type="submit" disabled={isSubmitting}>
            {isSubmitting ? <Loader2 className="animate-spin" aria-hidden /> : null}
            Enregistrer les paramètres
          </Button>
        </div>
      ) : null}
    </form>
  );
}

/** « Paramètres » (admin): every system setting, grouped by module, with explanations. */
export function SettingsView() {
  const query = useSystemSettings();
  if (query.isPending) return <SettingsSkeleton />;
  if (query.isError) {
    return (
      <div className="rounded-xl bg-card shadow-card">
        <ErrorState onRetry={() => void query.refetch()} />
      </div>
    );
  }
  return (
    <div className="flex max-w-3xl flex-col gap-6">
      <PageHeader
        title="Paramètres"
        description={`Les règles de calcul de SmartStock. Chaque modification est inscrite au journal. Dernière modification le ${formatDateTime(query.data.updated_at)}.`}
      />
      <SettingsForm key={query.data.updated_at} settings={query.data} />
    </div>
  );
}
