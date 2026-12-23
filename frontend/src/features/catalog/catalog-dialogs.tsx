"use client";

import { toast } from "sonner";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { messageOf } from "@/lib/api/client";

import {
  useDeleteCategory,
  useDeleteSupplier,
  useUpdateCategory,
  useUpdateProduct,
  useUpdateSupplier,
  type Category,
  type DeleteOutcome,
  type Supplier,
} from "./api";

type Named = { id: number; name: string };

/** « Archiver » a product: it leaves the lists and pickers, its history stays. */
export function ArchiveProductDialog({
  product,
  onClose,
  onArchived,
}: {
  product: Named | null;
  onClose: () => void;
  onArchived?: () => void;
}) {
  const update = useUpdateProduct();
  return (
    <ConfirmDialog
      open={product !== null}
      onClose={onClose}
      title={`Archiver « ${product?.name ?? ""} » ?`}
      description="Le produit disparaît des listes et des formulaires, son historique est conservé. Vous pourrez le restaurer depuis le filtre « Archivés ». Un produit qui a encore du stock ne peut pas être archivé."
      confirmLabel="Archiver le produit"
      destructive
      onConfirm={async () => {
        if (!product) return;
        try {
          await update.mutateAsync({ id: product.id, body: { is_active: false } });
          toast.success("Produit archivé", { description: product.name });
          onArchived?.();
        } catch (error) {
          toast.error("Archivage impossible", { description: messageOf(error) });
        }
      }}
    />
  );
}

/** Restores an archived product, category or supplier (no confirmation: harmless). */
export function useRestore() {
  const product = useUpdateProduct();
  const category = useUpdateCategory();
  const supplier = useUpdateSupplier();
  const mutations = { product, category, supplier };
  const labels = { product: "Produit", category: "Catégorie", supplier: "Fournisseur" };
  const done = { product: "restauré", category: "restaurée", supplier: "restauré" };

  return async (kind: keyof typeof mutations, item: Named) => {
    try {
      await mutations[kind].mutateAsync({ id: item.id, body: { is_active: true } });
      toast.success(`${labels[kind]} ${done[kind]}`, { description: item.name });
    } catch (error) {
      toast.error("Restauration impossible", { description: messageOf(error) });
    }
  };
}

function reportDeletion(outcome: DeleteOutcome, name: string, feminine: boolean) {
  const e = feminine ? "e" : "";
  if (outcome.archived) {
    toast.success(`${feminine ? "Catégorie archivée" : "Fournisseur archivé"}`, {
      description: `${name} a un historique : ${feminine ? "elle" : "il"} est archivé${e} plutôt que supprimé${e}.`,
    });
  } else {
    toast.success(`${feminine ? "Catégorie supprimée" : "Fournisseur supprimé"}`, {
      description: name,
    });
  }
}

/** « Supprimer » a category: deleted if empty, archived if archived products remain,
 * refused (with the number of products) while active products are attached. */
export function DeleteCategoryDialog({
  category,
  onClose,
}: {
  category: Category | null;
  onClose: () => void;
}) {
  const remove = useDeleteCategory();
  return (
    <ConfirmDialog
      open={category !== null}
      onClose={onClose}
      title={`Supprimer la catégorie « ${category?.name ?? ""} » ?`}
      description="Une catégorie vide est supprimée. Si des produits archivés y sont encore rattachés, elle est archivée pour garder l'historique. Une catégorie qui contient des produits actifs ne peut pas être supprimée."
      confirmLabel="Supprimer la catégorie"
      destructive
      onConfirm={async () => {
        if (!category) return;
        try {
          reportDeletion(await remove.mutateAsync(category.id), category.name, true);
        } catch (error) {
          toast.error("Suppression impossible", { description: messageOf(error) });
        }
      }}
    />
  );
}

/** « Supprimer » a supplier: same rule as categories. */
export function DeleteSupplierDialog({
  supplier,
  onClose,
  onDone,
}: {
  supplier: Supplier | null;
  onClose: () => void;
  onDone?: (outcome: DeleteOutcome) => void;
}) {
  const remove = useDeleteSupplier();
  return (
    <ConfirmDialog
      open={supplier !== null}
      onClose={onClose}
      title={`Supprimer le fournisseur « ${supplier?.name ?? ""} » ?`}
      description="Un fournisseur sans produit est supprimé. S'il reste lié à des produits archivés, il est archivé pour garder l'historique. Un fournisseur qui livre des produits actifs ne peut pas être supprimé."
      confirmLabel="Supprimer le fournisseur"
      destructive
      onConfirm={async () => {
        if (!supplier) return;
        try {
          const outcome = await remove.mutateAsync(supplier.id);
          reportDeletion(outcome, supplier.name, false);
          onDone?.(outcome);
        } catch (error) {
          toast.error("Suppression impossible", { description: messageOf(error) });
        }
      }}
    />
  );
}
