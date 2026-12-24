"use client";

import { ArchiveRestore, ClipboardList, Pencil, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { GroupedList, GroupedListItem } from "@/components/grouped-list";
import { PageHeader } from "@/components/page-header";
import { ErrorPage } from "@/components/states/error-page";
import { ErrorState } from "@/components/states/error-state";
import { OnPage, StatusBadge, ValuePill } from "@/components/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useIdParam } from "@/hooks/use-id-param";
import { ApiError } from "@/lib/api/client";
import { useSession } from "@/lib/auth/session";
import { LeadTimePanel, SupplyHistory } from "@/features/orders/supplier-supply";
import { formatPhone, formatQuantity } from "@/lib/format";

import { useProducts, useSupplier, type Supplier } from "./api";
import { DeleteSupplierDialog, useRestore } from "./catalog-dialogs";
import { RELATED_LIMIT, RelatedProducts } from "./related-products";
import { SupplierForm } from "./supplier-form";

export function SupplierSkeleton() {
  return (
    <div className="flex flex-col gap-6" aria-busy="true">
      <div className="space-y-3">
        <Skeleton className="h-4 w-40" />
        <Skeleton className="h-10 w-72" />
        <Skeleton className="h-5 w-56" />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Skeleton className="h-72 rounded-xl" />
        <Skeleton className="h-72 rounded-xl" />
      </div>
    </div>
  );
}

const NOT_FOUND = (
  <ErrorPage
    code={404}
    title="Fournisseur introuvable"
    description="Ce fournisseur n'existe pas. Revenez à la liste des fournisseurs pour le retrouver."
    action={{ label: "Voir les fournisseurs", href: "/fournisseurs" }}
  />
);

/** Loads the supplier of the URL; renders the 404, skeleton or error state meanwhile. */
function WithSupplier({ children }: { children: (supplier: Supplier) => React.ReactNode }) {
  const supplierId = useIdParam();
  const query = useSupplier(supplierId);
  if (supplierId === null || (query.error instanceof ApiError && query.error.status === 404)) {
    return NOT_FOUND;
  }
  if (query.isPending) return <SupplierSkeleton />;
  if (query.isError) {
    return (
      <div className="rounded-xl bg-card shadow-card">
        <ErrorState onRetry={() => void query.refetch()} />
      </div>
    );
  }
  return children(query.data);
}

function SuppliedProducts({ supplier }: { supplier: Supplier }) {
  const query = useProducts({
    supplier: [supplier.id],
    ordering: "name",
    page: 1,
    page_size: RELATED_LIMIT,
  });
  return (
    <section className="space-y-2">
      <h3 className="px-4 text-[0.8125rem] text-muted-foreground">Produits fournis</h3>
      <div className="rounded-xl bg-card px-5 py-3 shadow-card">
        <RelatedProducts
          products={query.data?.results}
          count={query.data?.count}
          isPending={query.isPending}
          isError={query.isError}
          onRetry={() => void query.refetch()}
          allHref={`/produits?fournisseur=${supplier.id}`}
          emptyText="Ce fournisseur ne livre encore aucun produit actif."
        />
      </div>
    </section>
  );
}

function SupplierDetail({ supplier }: { supplier: Supplier }) {
  const router = useRouter();
  const isAdmin = useSession().role === "ADMIN";
  const restore = useRestore();
  const [deleting, setDeleting] = useState(false);

  const newOrder = supplier.is_active ? (
    <Button variant={isAdmin ? "outline" : "default"} asChild>
      <Link href={`/commandes/nouveau?fournisseur=${supplier.id}`}>
        <ClipboardList strokeWidth={1.5} aria-hidden />
        Nouvelle commande
      </Link>
    </Button>
  ) : null;
  const actions = isAdmin ? (
    <div className="flex flex-wrap gap-2">
      {newOrder}
      {supplier.is_active ? (
        <Button variant="outline" onClick={() => setDeleting(true)}>
          <Trash2 strokeWidth={1.5} aria-hidden />
          Supprimer
        </Button>
      ) : (
        <Button variant="outline" onClick={() => void restore("supplier", supplier)}>
          <ArchiveRestore strokeWidth={1.5} aria-hidden />
          Restaurer
        </Button>
      )}
      <Button asChild>
        <Link href={`/fournisseurs/${supplier.id}/modifier`}>
          <Pencil strokeWidth={1.5} aria-hidden />
          Modifier
        </Link>
      </Button>
    </div>
  ) : null;

  const contact = [supplier.contact_person, supplier.phone && formatPhone(supplier.phone)]
    .filter(Boolean)
    .join(", ");
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={supplier.name}
        breadcrumbs={[{ label: "Fournisseurs", href: "/fournisseurs" }, { label: supplier.name }]}
        description={
          <span className="inline-flex flex-wrap items-center gap-2">
            {contact || "Aucun contact renseigné."}
            {!supplier.is_active ? (
              <OnPage>
                <StatusBadge tone="neutral">Archivé</StatusBadge>
              </OnPage>
            ) : null}
          </span>
        }
        actions={actions ?? newOrder}
      />
      <div className="grid content-start gap-6 lg:grid-cols-2">
        <GroupedList title="Informations">
          <GroupedListItem label="Personne à contacter">
            {supplier.contact_person || "Non renseignée"}
          </GroupedListItem>
          <GroupedListItem label="Téléphone">
            {supplier.phone ? (
              <a href={`tel:${supplier.phone}`} className="text-link tabular-nums hover:underline">
                {formatPhone(supplier.phone)}
              </a>
            ) : (
              "Non renseigné"
            )}
          </GroupedListItem>
          <GroupedListItem label="Adresse email">
            {supplier.email ? (
              <a href={`mailto:${supplier.email}`} className="text-link hover:underline">
                {supplier.email}
              </a>
            ) : (
              "Non renseignée"
            )}
          </GroupedListItem>
          <GroupedListItem label="Adresse">
            <span className="max-w-72 text-right whitespace-pre-line">
              {supplier.address || "Non renseignée"}
            </span>
          </GroupedListItem>
          <GroupedListItem
            label="Délai de livraison annoncé"
            description="Utilisé pour ses produits qui n'ont pas de délai propre."
          >
            <ValuePill>
              {formatQuantity(supplier.lead_time_days)}{" "}
              {supplier.lead_time_days > 1 ? "jours" : "jour"}
            </ValuePill>
          </GroupedListItem>
          <GroupedListItem label="Produits actifs">
            <span className="tabular-nums">{formatQuantity(supplier.product_count)}</span>
          </GroupedListItem>
        </GroupedList>
        <div className="flex flex-col gap-6">
          <LeadTimePanel supplierId={supplier.id} />
          <SuppliedProducts supplier={supplier} />
        </div>
      </div>
      <SupplyHistory supplierId={supplier.id} />
      <DeleteSupplierDialog
        supplier={deleting ? supplier : null}
        onClose={() => setDeleting(false)}
        onDone={(outcome) => (outcome.archived ? null : router.push("/fournisseurs"))}
      />
    </div>
  );
}

export function SupplierDetailView() {
  return <WithSupplier>{(supplier) => <SupplierDetail supplier={supplier} />}</WithSupplier>;
}

export function NewSupplierView() {
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Nouveau fournisseur"
        description="Les produits du catalogue sont rattachés à leur fournisseur principal."
        breadcrumbs={[{ label: "Fournisseurs", href: "/fournisseurs" }, { label: "Nouveau" }]}
      />
      <SupplierForm />
    </div>
  );
}

export function EditSupplierView() {
  return (
    <WithSupplier>
      {(supplier) => (
        <div className="flex flex-col gap-6">
          <PageHeader
            title={`Modifier ${supplier.name}`}
            breadcrumbs={[
              { label: "Fournisseurs", href: "/fournisseurs" },
              { label: supplier.name, href: `/fournisseurs/${supplier.id}` },
              { label: "Modifier" },
            ]}
          />
          <SupplierForm supplier={supplier} />
        </div>
      )}
    </WithSupplier>
  );
}
