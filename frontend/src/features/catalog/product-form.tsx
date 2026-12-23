"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Controller, useForm } from "react-hook-form";
import { toast } from "sonner";

import { Combobox } from "@/components/combobox";
import { FormAlert } from "@/components/form-alert";
import { FormField } from "@/components/form-field";
import { FormFooter, FormSection, useSubmitError } from "@/components/form-page";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";

import {
  useCategoryOptions,
  useCreateProduct,
  useSupplierOptions,
  useUpdateProduct,
  type ProductDetail,
} from "./api";
import { productSchema, type ProductInput, type ProductValues } from "./schemas";

const FIELDS = {
  name: "name",
  reference: "reference",
  description: "description",
  category: "category",
  supplier: "supplier",
  unit_price: "unit_price",
  min_threshold: "min_threshold",
  lead_time_days: "lead_time_days",
} as const;

function defaultsOf(product?: ProductDetail): ProductInput {
  return {
    name: product?.name ?? "",
    reference: product?.reference ?? "",
    description: product?.description ?? "",
    category: product ? String(product.category.id) : "",
    supplier: product ? String(product.supplier.id) : "",
    unit_price: product ? product.unit_price.replace(".", ",") : "",
    min_threshold: product ? String(product.min_threshold) : "",
    lead_time_days: product?.lead_time_days ? String(product.lead_time_days) : "",
  };
}

/** Nothing to pick yet on a fresh database: say what to create first, with links. */
function MissingPrerequisites({
  categories,
  suppliers,
}: {
  categories: boolean;
  suppliers: boolean;
}) {
  if (categories && suppliers) return null;
  return (
    <div role="status" className="rounded-xl bg-card p-5 text-sm shadow-card">
      <p className="font-medium">Un produit appartient à une catégorie et à un fournisseur.</p>
      <p className="mt-1 text-muted-foreground">
        Créez d&apos;abord{" "}
        {!categories ? (
          <Link href="/categories" className="text-link underline underline-offset-2">
            une catégorie
          </Link>
        ) : null}
        {!categories && !suppliers ? " et " : null}
        {!suppliers ? (
          <Link href="/fournisseurs/nouveau" className="text-link underline underline-offset-2">
            un fournisseur
          </Link>
        ) : null}
        , puis revenez à ce formulaire.
      </p>
    </div>
  );
}

/**
 * « Nouveau produit » / « Modifier le produit »: identification, classification, price and
 * thresholds. The quantity is not here: it changes only through stock movements.
 */
export function ProductForm({ product }: { product?: ProductDetail }) {
  const router = useRouter();
  const create = useCreateProduct();
  const update = useUpdateProduct();
  const categories = useCategoryOptions();
  const suppliers = useSupplierOptions();
  const { register, control, handleSubmit, formState, setError } = useForm<
    ProductInput,
    unknown,
    ProductValues
  >({ resolver: zodResolver(productSchema), defaultValues: defaultsOf(product) });
  const { errors, isSubmitting } = formState;
  const { formError, clear, fail } = useSubmitError(setError, FIELDS);
  const cancelHref = product ? `/produits/${product.id}` : "/produits";

  const submit = handleSubmit(async (values) => {
    clear();
    try {
      const saved = product
        ? await update.mutateAsync({ id: product.id, body: values })
        : await create.mutateAsync(values);
      toast.success(product ? "Produit enregistré" : "Produit créé", {
        description: `${saved.reference} · ${saved.name}`,
      });
      router.push(`/produits/${saved.id}`);
    } catch (error) {
      fail(error);
    }
  });

  const categoryOptions = (categories.data ?? []).map((category) => ({
    value: String(category.id),
    label: category.name,
  }));
  const supplierOptions = (suppliers.data ?? []).map((supplier) => ({
    value: String(supplier.id),
    label: supplier.name,
    meta: `${supplier.lead_time_days} j`,
  }));

  return (
    <form method="post" onSubmit={submit} noValidate className="flex flex-col gap-4">
      {categories.isSuccess && suppliers.isSuccess ? (
        <MissingPrerequisites
          categories={categoryOptions.length > 0}
          suppliers={supplierOptions.length > 0}
        />
      ) : null}
      <FormAlert message={formError} />
      <div className="rounded-xl bg-card shadow-card">
        <FormSection
          title="Identification"
          description="Le nom et la référence servent à retrouver le produit partout dans SmartStock."
        >
          <FormField label="Nom du produit" required error={errors.name?.message}>
            {(c) => <Input {...c} {...register("name")} autoComplete="off" />}
          </FormField>
          <FormField
            label="Référence"
            required
            description="Unique, enregistrée en majuscules (ex. ALI-00012)."
            error={errors.reference?.message}
          >
            {(c) => (
              <Input {...c} {...register("reference")} autoComplete="off" className="font-mono" />
            )}
          </FormField>
          <FormField
            label="Description"
            className="md:col-span-2"
            error={errors.description?.message}
          >
            {(c) => <Textarea {...c} {...register("description")} rows={3} />}
          </FormField>
        </FormSection>
        <FormSection
          title="Classement"
          description="La catégorie range le produit ; le fournisseur est celui qui le livre."
        >
          <Controller
            control={control}
            name="category"
            render={({ field }) => (
              <FormField label="Catégorie" required error={errors.category?.message}>
                {(c) => (
                  <Combobox
                    {...c}
                    options={categoryOptions}
                    value={field.value}
                    onValueChange={field.onChange}
                    placeholder="Choisir une catégorie"
                    searchPlaceholder="Rechercher une catégorie…"
                    emptyText="Aucune catégorie active."
                  />
                )}
              </FormField>
            )}
          />
          <Controller
            control={control}
            name="supplier"
            render={({ field }) => (
              <FormField label="Fournisseur" required error={errors.supplier?.message}>
                {(c) => (
                  <Combobox
                    {...c}
                    options={supplierOptions}
                    value={field.value}
                    onValueChange={field.onChange}
                    placeholder="Choisir un fournisseur"
                    searchPlaceholder="Rechercher un fournisseur…"
                    emptyText="Aucun fournisseur actif."
                  />
                )}
              </FormField>
            )}
          />
        </FormSection>
        <FormSection
          title="Prix et seuils"
          description="Le stock part de 0 et ne change que par les mouvements d'entrée et de sortie."
        >
          <FormField
            label="Prix unitaire"
            required
            description="En MRU, par exemple 450 ou 450,50."
            error={errors.unit_price?.message}
          >
            {(c) => <Input {...c} {...register("unit_price")} inputMode="decimal" />}
          </FormField>
          <FormField
            label="Seuil minimal"
            required
            description="À ce niveau ou en dessous, le stock est « faible »."
            error={errors.min_threshold?.message}
          >
            {(c) => <Input {...c} {...register("min_threshold")} inputMode="numeric" />}
          </FormField>
          <FormField
            label="Délai de livraison propre"
            description="En jours. Vide : le délai du fournisseur s'applique."
            error={errors.lead_time_days?.message}
          >
            {(c) => <Input {...c} {...register("lead_time_days")} inputMode="numeric" />}
          </FormField>
        </FormSection>
      </div>
      <FormFooter
        cancelHref={cancelHref}
        pending={isSubmitting}
        submitLabel={product ? "Enregistrer" : "Créer le produit"}
      />
    </form>
  );
}
