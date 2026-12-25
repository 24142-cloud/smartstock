"use client";

import {
  Archive,
  ArchiveRestore,
  ArrowDownToLine,
  ArrowUpFromLine,
  MoreHorizontal,
  Pencil,
  SlidersHorizontal,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { GroupedList, GroupedListItem } from "@/components/grouped-list";
import { PageHeader } from "@/components/page-header";
import { ErrorPage } from "@/components/states/error-page";
import { ErrorState } from "@/components/states/error-state";
import { OnPage, StatusBadge, StockStatusBadge, ValuePill } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Skeleton } from "@/components/ui/skeleton";
import { ClassCell } from "@/features/analytics/classes";
import { ProductClassification } from "@/features/analytics/product-classification";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ProductAnomalies } from "@/features/anomalies/product-anomalies";
import { ProductForecastContent } from "@/features/forecasts/product-forecast";
import { useMovementSheet } from "@/features/movements/movement-sheet";
import { ProductMovements, StockLevelCard } from "@/features/movements/product-stock";
import { useLeadTimeStats } from "@/features/orders/api";
import { ProductOrders } from "@/features/orders/product-orders";
import { measuredLabel } from "@/features/orders/supplier-supply";
import {
  ProductRecommendationCard,
  ProductReplenishment,
} from "@/features/replenishment/product-replenishment";
import { useIdParam } from "@/hooks/use-id-param";
import { useListParams } from "@/hooks/use-list-params";
import { ApiError } from "@/lib/api/client";
import { useSession } from "@/lib/auth/session";
import { formatCurrency, formatDateTime, formatQuantity, formatWholeCurrency } from "@/lib/format";

import { useProduct, type ProductDetail } from "./api";
import { ArchiveProductDialog, useRestore } from "./catalog-dialogs";

export function ProductDetailSkeleton() {
  return (
    <div className="flex flex-col gap-6" aria-busy="true">
      <div className="space-y-3">
        <Skeleton className="h-4 w-40" />
        <Skeleton className="h-10 w-80" />
        <Skeleton className="h-5 w-64" />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Skeleton className="h-72 rounded-xl" />
        <Skeleton className="h-72 rounded-xl" />
      </div>
    </div>
  );
}

function plural(count: number, word: string) {
  return `${formatQuantity(count)} ${count > 1 ? `${word}s` : word}`;
}

/** The main supplier's delay as measured on its received orders (what replenishment uses). */
function MeasuredLeadTime({ product }: { product: ProductDetail }) {
  const query = useLeadTimeStats(product.supplier.id);
  const count = query.data?.measured.sample_size ?? 0;
  const label = query.data ? measuredLabel(query.data) : null;
  return (
    <GroupedListItem
      label="Délai mesuré du fournisseur"
      description={
        query.data
          ? count > 0
            ? `Moyenne ± écart type sur ${plural(count, "livraison")} reçues en entier.`
            : "Aucune commande de ce fournisseur reçue en entier."
          : undefined
      }
    >
      {query.isPending ? (
        <Skeleton className="h-5 w-24" />
      ) : query.isError ? (
        <span className="text-muted-foreground">Indisponible</span>
      ) : (
        <span className="tabular-nums" data-testid="product-measured-lead-time">
          {label ?? "Pas encore mesuré"}
        </span>
      )}
    </GroupedListItem>
  );
}

function Informations({ product }: { product: ProductDetail }) {
  const ownLeadTime = product.lead_time_days !== null && product.lead_time_days !== undefined;
  return (
    <div className="grid content-start gap-6 lg:grid-cols-2">
      <GroupedList title="Informations">
        <GroupedListItem label="Référence">
          <span className="font-mono text-xs">{product.reference}</span>
        </GroupedListItem>
        <GroupedListItem label="Catégorie">
          <span className="inline-flex items-center gap-2">
            {product.category.name}
            {!product.category.is_active ? (
              <StatusBadge tone="neutral">Archivée</StatusBadge>
            ) : null}
          </span>
        </GroupedListItem>
        <GroupedListItem label="Fournisseur">
          <Link
            href={`/fournisseurs/${product.supplier.id}`}
            className="text-link underline-offset-2 hover:underline"
          >
            {product.supplier.name}
          </Link>
        </GroupedListItem>
        <GroupedListItem
          label="Délai de livraison"
          description={
            ownLeadTime ? "Propre à ce produit." : "Celui du fournisseur, faute de délai propre."
          }
        >
          <ValuePill>{plural(product.effective_lead_time_days, "jour")}</ValuePill>
        </GroupedListItem>
        <MeasuredLeadTime product={product} />
        <GroupedListItem label="Description">
          <span className="max-w-72 text-right whitespace-pre-line">
            {product.description || "Aucune description."}
          </span>
        </GroupedListItem>
      </GroupedList>
      <div className="flex flex-col gap-6">
        <GroupedList
          title="Stock et prix"
          footer="Le stock change uniquement par les mouvements d'entrée, de sortie et d'ajustement."
        >
          <GroupedListItem label="Stock actuel">
            <span className="font-medium text-foreground tabular-nums">
              {plural(product.quantity, "unité")}
            </span>
          </GroupedListItem>
          <GroupedListItem
            label="En commande"
            description="Reste à recevoir sur les commandes en cours."
          >
            {product.quantity_on_order > 0 ? (
              <Link
                href={`/commandes?produit=${product.id}&statut=PENDING&statut=PARTIALLY_RECEIVED`}
                className="text-link tabular-nums underline-offset-2 hover:underline"
              >
                {plural(product.quantity_on_order, "unité")}
              </Link>
            ) : (
              <span className="tabular-nums">Aucune</span>
            )}
          </GroupedListItem>
          <GroupedListItem
            label="Seuil minimal"
            description="À ce niveau ou en dessous, le stock est « faible »."
          >
            <span className="tabular-nums">{plural(product.min_threshold, "unité")}</span>
          </GroupedListItem>
          <GroupedListItem label="Prix unitaire">
            <span className="tabular-nums">{formatCurrency(product.unit_price)}</span>
          </GroupedListItem>
          <GroupedListItem label="Valeur du stock" description="Stock actuel × prix unitaire.">
            <span className="tabular-nums">{formatWholeCurrency(product.stock_value)}</span>
          </GroupedListItem>
        </GroupedList>
        <GroupedList title="Suivi">
          <GroupedListItem label="Créé le">
            <span className="tabular-nums">{formatDateTime(product.created_at)}</span>
          </GroupedListItem>
          <GroupedListItem label="Dernière modification">
            <span className="tabular-nums">{formatDateTime(product.updated_at)}</span>
          </GroupedListItem>
        </GroupedList>
      </div>
    </div>
  );
}

const TABS = {
  apercu: "Vue d'ensemble",
  mouvements: "Mouvements",
  previsions: "Prévisions",
  reapprovisionnement: "Réapprovisionnement",
  commandes: "Commandes",
  anomalies: "Anomalies",
} as const;
type Tab = keyof typeof TABS;
const isTab = (value: string | null): value is Tab => value !== null && value in TABS;

/**
 * Product page: header (status, quick movement actions, admin menu), then the tabs
 * « Vue d'ensemble » (stock chart, information, recommendation, class), « Mouvements »,
 * « Prévisions », « Réapprovisionnement » and « Commandes »
 * (`?onglet=`).
 */
export function ProductDetailView() {
  const productId = useIdParam();
  const query = useProduct(productId);
  const router = useRouter();
  const isAdmin = useSession().role === "ADMIN";
  const restore = useRestore();
  const openMovement = useMovementSheet();
  const { params, update } = useListParams();
  const [archiving, setArchiving] = useState(false);
  const requested = params.get("onglet");
  const tab: Tab = isTab(requested) ? requested : "apercu";

  if (productId === null || (query.error instanceof ApiError && query.error.status === 404)) {
    return (
      <ErrorPage
        code={404}
        title="Produit introuvable"
        description="Ce produit n'existe pas. Revenez au catalogue pour le retrouver."
        action={{ label: "Voir les produits", href: "/produits" }}
      />
    );
  }
  if (query.isPending) return <ProductDetailSkeleton />;
  if (query.isError) {
    return (
      <div className="rounded-xl bg-card shadow-card">
        <ErrorState onRetry={() => void query.refetch()} />
      </div>
    );
  }

  const product = query.data;
  const record = (type: "IN" | "OUT" | "ADJUSTMENT") =>
    openMovement({ type, productId: product.id });
  const actions = (
    <div className="flex flex-wrap gap-2">
      {product.is_active ? (
        <>
          <Button variant="outline" onClick={() => record("IN")}>
            <ArrowDownToLine strokeWidth={1.5} aria-hidden />
            Enregistrer une entrée
          </Button>
          <Button onClick={() => record("OUT")}>
            <ArrowUpFromLine strokeWidth={1.5} aria-hidden />
            Enregistrer une sortie
          </Button>
        </>
      ) : null}
      {product.is_active || isAdmin ? (
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="outline" size="icon" aria-label="Plus d'actions sur le produit">
              <MoreHorizontal strokeWidth={1.5} aria-hidden />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            {product.is_active ? (
              <DropdownMenuItem onSelect={() => record("ADJUSTMENT")}>
                <SlidersHorizontal strokeWidth={1.5} aria-hidden />
                Enregistrer un ajustement
              </DropdownMenuItem>
            ) : null}
            {isAdmin ? (
              <>
                {product.is_active ? <DropdownMenuSeparator /> : null}
                <DropdownMenuItem onSelect={() => router.push(`/produits/${product.id}/modifier`)}>
                  <Pencil strokeWidth={1.5} aria-hidden />
                  Modifier
                </DropdownMenuItem>
                {product.is_active ? (
                  <DropdownMenuItem variant="destructive" onSelect={() => setArchiving(true)}>
                    <Archive strokeWidth={1.5} aria-hidden />
                    Archiver
                  </DropdownMenuItem>
                ) : (
                  <DropdownMenuItem onSelect={() => void restore("product", product)}>
                    <ArchiveRestore strokeWidth={1.5} aria-hidden />
                    Restaurer
                  </DropdownMenuItem>
                )}
              </>
            ) : null}
          </DropdownMenuContent>
        </DropdownMenu>
      ) : null}
    </div>
  );

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={product.name}
        breadcrumbs={[{ label: "Produits", href: "/produits" }, { label: product.reference }]}
        description={
          <span className="inline-flex flex-wrap items-center gap-2">
            <span className="font-mono text-sm">{product.reference}</span>
            {product.category.name}
            <OnPage>
              <StockStatusBadge status={product.stock_status} />
            </OnPage>
            {product.abc_class ? (
              <OnPage>
                <ClassCell abc={product.abc_class} xyz={product.xyz_class} />
              </OnPage>
            ) : null}
            {!product.is_active ? (
              <OnPage>
                <StatusBadge tone="neutral">Archivé</StatusBadge>
              </OnPage>
            ) : null}
          </span>
        }
        actions={actions}
      />
      <Tabs
        value={tab}
        onValueChange={(value) => update({ onglet: value === "apercu" ? null : value })}
        className="gap-6"
      >
        <TabsList>
          {(Object.keys(TABS) as Tab[]).map((value) => (
            <TabsTrigger key={value} value={value}>
              {TABS[value]}
            </TabsTrigger>
          ))}
        </TabsList>
        <TabsContent value="apercu" className="flex flex-col gap-6">
          <StockLevelCard product={product} />
          <Informations product={product} />
          <ProductRecommendationCard productId={product.id} />
          <ProductClassification productId={product.id} />
        </TabsContent>
        <TabsContent value="mouvements">
          <ProductMovements product={product} />
        </TabsContent>
        <TabsContent value="previsions">
          <ProductForecastContent productId={product.id} />
        </TabsContent>
        <TabsContent value="reapprovisionnement">
          <ProductReplenishment productId={product.id} />
        </TabsContent>
        <TabsContent value="anomalies">
          <ProductAnomalies productId={product.id} />
        </TabsContent>
        <TabsContent value="commandes">
          <ProductOrders product={product} />
        </TabsContent>
      </Tabs>
      <ArchiveProductDialog
        product={archiving ? product : null}
        onClose={() => setArchiving(false)}
      />
    </div>
  );
}
