"use client";

import { format, parse, subDays } from "date-fns";
import { Eye, EyeOff, FileSpreadsheet, FileText, Loader2 } from "lucide-react";
import { useId, useState } from "react";
import { toast } from "sonner";

import { DataTableFacetedFilter, type FilterOption } from "@/components/data-table/faceted-filter";
import { PeriodFilter, periodLabel, type Period } from "@/components/data-table/period-filter";
import { PageHeader } from "@/components/page-header";
import { STOCK_STATUS } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ABC_OPTIONS } from "@/features/analytics/classes";
import { useCategoryOptions, useProductOptions, useSupplierOptions } from "@/features/catalog/api";
import { MOVEMENT_TYPES, OUT_REASONS, useMovementAuthors } from "@/features/movements/api";
import { zonedParts } from "@/lib/format";

import {
  downloadReport,
  joined,
  problemOf,
  useReportPreview,
  type FileFormat,
  type ReportKind,
  type ReportQuery,
} from "./api";
import { ReportPreview } from "./report-preview";

const STATUS_OPTIONS: FilterOption[] = Object.entries(STOCK_STATUS).map(([value, entry]) => ({
  value,
  label: entry.label,
}));
const TYPE_OPTIONS = Object.entries(MOVEMENT_TYPES).map(([value, label]) => ({ value, label }));
const REASON_OPTIONS = Object.entries(OUT_REASONS).map(([value, label]) => ({ value, label }));

/** The last `days` days up to today (business time zone), both ends included. */
function lastDays(days: number): Required<Period> {
  const today = zonedParts(new Date()).day;
  const start = subDays(parse(today, "yyyy-MM-dd", new Date()), days - 1);
  return { from: format(start, "yyyy-MM-dd"), to: today };
}

function useOptions() {
  const categories = useCategoryOptions();
  const suppliers = useSupplierOptions();
  return {
    categories: (categories.data ?? []).map((item) => ({
      value: String(item.id),
      label: item.name,
    })),
    suppliers: (suppliers.data ?? []).map((item) => ({ value: String(item.id), label: item.name })),
  };
}

/** One report: description, filters, « Aperçu », « PDF », « Excel ». */
function ReportCard({
  kind,
  title,
  description,
  query,
  filters,
  canReset,
  onReset,
}: {
  kind: ReportKind;
  title: string;
  description: string;
  query: ReportQuery;
  filters: React.ReactNode;
  canReset: boolean;
  onReset: () => void;
}) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState<FileFormat | null>(null);
  const preview = useReportPreview(kind, query, open);

  const download = async (fileFormat: FileFormat) => {
    setBusy(fileFormat);
    try {
      const filename = await downloadReport(kind, query, fileFormat);
      toast.success(fileFormat === "pdf" ? "PDF téléchargé" : "Fichier Excel téléchargé", {
        description: filename,
      });
    } catch (error) {
      toast.error("Téléchargement impossible", { description: problemOf(error) });
    } finally {
      setBusy(null);
    }
  };

  return (
    <Card className="gap-0 p-0" role="region" aria-labelledby={`${id}-title`}>
      <div className="flex flex-wrap items-start justify-between gap-4 px-6 pt-6 pb-4">
        <div className="max-w-2xl min-w-0 space-y-1">
          <h2 id={`${id}-title`} className="text-headline font-bold">
            {title}
          </h2>
          <p className="text-sm text-muted-foreground">{description}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            aria-expanded={open}
            aria-controls={`${id}-preview`}
            onClick={() => setOpen((value) => !value)}
          >
            {open ? (
              <EyeOff strokeWidth={1.5} aria-hidden />
            ) : (
              <Eye strokeWidth={1.5} aria-hidden />
            )}
            {open ? "Masquer l'aperçu" : "Aperçu"}
          </Button>
          <Button
            variant="outline"
            aria-label={`Télécharger « ${title} » en PDF`}
            disabled={busy !== null}
            onClick={() => void download("pdf")}
          >
            {busy === "pdf" ? (
              <Loader2 className="animate-spin" aria-hidden />
            ) : (
              <FileText strokeWidth={1.5} aria-hidden />
            )}
            PDF
          </Button>
          <Button
            variant="outline"
            aria-label={`Télécharger « ${title} » en Excel`}
            disabled={busy !== null}
            onClick={() => void download("xlsx")}
          >
            {busy === "xlsx" ? (
              <Loader2 className="animate-spin" aria-hidden />
            ) : (
              <FileSpreadsheet strokeWidth={1.5} aria-hidden />
            )}
            Excel
          </Button>
        </div>
      </div>
      <div
        role="group"
        aria-label={`Filtres : ${title}`}
        className="flex flex-wrap items-center gap-2 px-6 pb-6"
      >
        {filters}
        {canReset ? (
          <Button variant="ghost" size="sm" onClick={onReset}>
            Réinitialiser
          </Button>
        ) : null}
      </div>
      <div id={`${id}-preview`} className={open ? "border-t border-border" : "hidden"}>
        {open ? <ReportPreview query={preview} /> : null}
      </div>
    </Card>
  );
}

function StockStateCard() {
  const options = useOptions();
  const [categories, setCategories] = useState<string[]>([]);
  const [suppliers, setSuppliers] = useState<string[]>([]);
  const [statuses, setStatuses] = useState<string[]>([]);
  const query: ReportQuery = {
    category: joined(categories),
    supplier: joined(suppliers),
    stock_status: joined(statuses),
  };
  return (
    <ReportCard
      kind="stock-state"
      title="État du stock"
      description="Quantité, seuil, valeur et état de chaque produit actif à l'instant du téléchargement, avec la répartition par catégorie."
      query={query}
      canReset={categories.length + suppliers.length + statuses.length > 0}
      onReset={() => {
        setCategories([]);
        setSuppliers([]);
        setStatuses([]);
      }}
      filters={
        <>
          <DataTableFacetedFilter
            title="Catégorie"
            options={options.categories}
            selected={categories}
            onSelectedChange={setCategories}
          />
          <DataTableFacetedFilter
            title="Fournisseur"
            options={options.suppliers}
            selected={suppliers}
            onSelectedChange={setSuppliers}
          />
          <DataTableFacetedFilter
            title="État"
            options={STATUS_OPTIONS}
            selected={statuses}
            onSelectedChange={setStatuses}
          />
        </>
      }
    />
  );
}

function PerformanceCard() {
  const options = useOptions();
  const [period, setPeriod] = useState<Required<Period>>(() => lastDays(90));
  const [categories, setCategories] = useState<string[]>([]);
  const [suppliers, setSuppliers] = useState<string[]>([]);
  const [classes, setClasses] = useState<string[]>([]);
  const query: ReportQuery = {
    date_from: period.from,
    date_to: period.to,
    category: joined(categories),
    supplier: joined(suppliers),
    abc_class: joined(classes),
  };
  const defaults = lastDays(90);
  return (
    <ReportCard
      kind="product-performance"
      title="Performance des produits"
      description="Demande, stock moyen, rotation, couverture, jours de rupture et classe ABC/XYZ de chaque produit sur la période (90 derniers jours par défaut)."
      query={query}
      canReset={
        categories.length + suppliers.length + classes.length > 0 ||
        period.from !== defaults.from ||
        period.to !== defaults.to
      }
      onReset={() => {
        setPeriod(lastDays(90));
        setCategories([]);
        setSuppliers([]);
        setClasses([]);
      }}
      filters={
        <>
          <PeriodFilter
            value={period}
            onValueChange={(next) =>
              setPeriod(next.from && next.to ? { from: next.from, to: next.to } : lastDays(90))
            }
          />
          <span className="text-sm text-muted-foreground tabular-nums">{periodLabel(period)}</span>
          <DataTableFacetedFilter
            title="Catégorie"
            options={options.categories}
            selected={categories}
            onSelectedChange={setCategories}
          />
          <DataTableFacetedFilter
            title="Fournisseur"
            options={options.suppliers}
            selected={suppliers}
            onSelectedChange={setSuppliers}
          />
          <DataTableFacetedFilter
            title="Classe ABC"
            options={ABC_OPTIONS}
            selected={classes}
            onSelectedChange={setClasses}
          />
        </>
      }
    />
  );
}

function MovementsCard() {
  const options = useOptions();
  const products = useProductOptions();
  const authors = useMovementAuthors();
  const [period, setPeriod] = useState<Required<Period>>(() => lastDays(30));
  const [types, setTypes] = useState<string[]>([]);
  const [reasons, setReasons] = useState<string[]>([]);
  const [productIds, setProductIds] = useState<string[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [authorIds, setAuthorIds] = useState<string[]>([]);
  const query: ReportQuery = {
    date_from: period.from,
    date_to: period.to,
    movement_type: joined(types),
    reason: joined(reasons),
    product: joined(productIds),
    category: joined(categories),
    created_by: joined(authorIds),
  };
  const defaults = lastDays(30);
  const selected =
    types.length + reasons.length + productIds.length + categories.length + authorIds.length;
  return (
    <ReportCard
      kind="movements"
      title="Historique des mouvements"
      description="Entrées, sorties et ajustements de la période (30 derniers jours par défaut), avec les totaux par type et par motif."
      query={query}
      canReset={selected > 0 || period.from !== defaults.from || period.to !== defaults.to}
      onReset={() => {
        setPeriod(lastDays(30));
        setTypes([]);
        setReasons([]);
        setProductIds([]);
        setCategories([]);
        setAuthorIds([]);
      }}
      filters={
        <>
          <PeriodFilter
            value={period}
            onValueChange={(next) =>
              setPeriod(next.from && next.to ? { from: next.from, to: next.to } : lastDays(30))
            }
          />
          <span className="text-sm text-muted-foreground tabular-nums">{periodLabel(period)}</span>
          <DataTableFacetedFilter
            title="Type"
            options={TYPE_OPTIONS}
            selected={types}
            onSelectedChange={setTypes}
          />
          <DataTableFacetedFilter
            title="Motif"
            options={REASON_OPTIONS}
            selected={reasons}
            onSelectedChange={setReasons}
          />
          <DataTableFacetedFilter
            title="Produit"
            options={(products.data ?? []).map((item) => ({
              value: String(item.id),
              label: item.name,
            }))}
            selected={productIds}
            onSelectedChange={setProductIds}
          />
          <DataTableFacetedFilter
            title="Catégorie"
            options={options.categories}
            selected={categories}
            onSelectedChange={setCategories}
          />
          <DataTableFacetedFilter
            title="Saisi par"
            options={(authors.data ?? []).map((item) => ({
              value: String(item.id),
              label: item.full_name,
            }))}
            selected={authorIds}
            onSelectedChange={setAuthorIds}
          />
        </>
      }
    />
  );
}

/** « Rapports »: the three reports of cahier §5.8, previewed and downloaded as PDF / Excel. */
export function ReportsView() {
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Rapports"
        description="Choisissez la période et les filtres, vérifiez l'aperçu, puis téléchargez le rapport en PDF ou en Excel."
      />
      <StockStateCard />
      <PerformanceCard />
      <MovementsCard />
    </div>
  );
}
