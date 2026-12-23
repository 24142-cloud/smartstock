"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Loader2 } from "lucide-react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { FormAlert } from "@/components/form-alert";
import { FormField } from "@/components/form-field";
import { useSubmitError } from "@/components/form-page";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";

import { useCreateCategory, useUpdateCategory, type Category } from "./api";
import { categorySchema, type CategoryValues } from "./schemas";

/** What the dialog edits: a new category, or an existing one. */
export type CategoryDialogState = { mode: "create" } | { mode: "edit"; category: Category } | null;

/** « Nouvelle catégorie » / « Modifier la catégorie »: name and description. */
export function CategoryDialog({
  state,
  onClose,
}: {
  state: CategoryDialogState;
  onClose: () => void;
}) {
  return (
    <Dialog open={state !== null} onOpenChange={(open) => (open ? null : onClose())}>
      <DialogContent className="sm:max-w-md">
        {/* Mounted at each opening: the form starts from the category, without old errors. */}
        {state ? (
          <CategoryForm
            category={state.mode === "edit" ? state.category : null}
            onClose={onClose}
          />
        ) : null}
      </DialogContent>
    </Dialog>
  );
}

function CategoryForm({ category, onClose }: { category: Category | null; onClose: () => void }) {
  const create = useCreateCategory();
  const update = useUpdateCategory();
  const { register, handleSubmit, formState, setError } = useForm<CategoryValues>({
    resolver: zodResolver(categorySchema),
    defaultValues: { name: category?.name ?? "", description: category?.description ?? "" },
  });
  const { errors, isSubmitting } = formState;
  const { formError, clear, fail } = useSubmitError(setError, {
    name: "name",
    description: "description",
  });

  const submit = handleSubmit(async (values) => {
    clear();
    try {
      const saved = category
        ? await update.mutateAsync({ id: category.id, body: values })
        : await create.mutateAsync(values);
      toast.success(category ? "Catégorie enregistrée" : "Catégorie créée", {
        description: saved.name,
      });
      onClose();
    } catch (error) {
      fail(error);
    }
  });

  return (
    <form method="post" onSubmit={submit} noValidate className="flex flex-col gap-5">
      <DialogHeader>
        <DialogTitle>{category ? "Modifier la catégorie" : "Nouvelle catégorie"}</DialogTitle>
        <DialogDescription>
          Les catégories rangent les produits dans les listes, les filtres et les rapports.
        </DialogDescription>
      </DialogHeader>
      <FormAlert message={formError} />
      <FormField label="Nom" required error={errors.name?.message}>
        {(c) => <Input {...c} {...register("name")} autoComplete="off" />}
      </FormField>
      <FormField
        label="Description"
        description="Facultative : ce que la catégorie regroupe."
        error={errors.description?.message}
      >
        {(c) => <Textarea {...c} {...register("description")} rows={3} />}
      </FormField>
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose} disabled={isSubmitting}>
          Annuler
        </Button>
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting ? <Loader2 className="animate-spin" aria-hidden /> : null}
          {category ? "Enregistrer" : "Créer la catégorie"}
        </Button>
      </DialogFooter>
    </form>
  );
}
