"use client";

import { Loader2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import type { FieldValues, Path, UseFormSetError } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { applyApiErrors } from "@/lib/api/form-errors";

/** A titled form section: title and help on the left, fields on the right (two columns). */
export function FormSection({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: React.ReactNode;
}) {
  return (
    <section className="grid gap-6 border-b border-border p-6 last:border-b-0 lg:grid-cols-[16rem_1fr]">
      <div className="space-y-1">
        <h2 className="text-headline font-bold">{title}</h2>
        <p className="text-sm text-muted-foreground">{description}</p>
      </div>
      <div className="grid content-start gap-5 md:grid-cols-2">{children}</div>
    </section>
  );
}

/** Sticky footer « Annuler » / « Enregistrer » at the bottom of a form page. */
export function FormFooter({
  pending,
  submitLabel,
  cancelHref,
}: {
  pending: boolean;
  submitLabel: string;
  cancelHref: string;
}) {
  return (
    <div className="material sticky bottom-0 z-10 -mx-4 flex justify-end gap-2 border-t border-border bg-material px-4 py-3 md:-mx-8 md:px-8">
      <Button variant="outline" asChild>
        <Link href={cancelHref}>Annuler</Link>
      </Button>
      <Button type="submit" disabled={pending}>
        {pending ? <Loader2 className="animate-spin" aria-hidden /> : null}
        {submitLabel}
      </Button>
    </div>
  );
}

/**
 * The API's refusal of a form: field messages go to their fields (`fields` maps API
 * fields to form fields), anything else to the banner (`formError`).
 */
export function useSubmitError<T extends FieldValues>(
  setError: UseFormSetError<T>,
  fields: Partial<Record<string, Path<T>>>,
) {
  const [formError, setFormError] = useState<string | null>(null);
  const fail = (error: unknown) => setFormError(applyApiErrors(error, setError, fields));
  return { formError, clear: () => setFormError(null), fail };
}
