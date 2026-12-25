"use client";

import { Loader2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Field, FieldError, FieldLabel } from "@/components/ui/field";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, messageOf } from "@/lib/api/client";

import { useDismissRecommendation, type Recommendation } from "./api";

/** « Ignorer » a recommendation: the reason is required and kept in the history. */
export function DismissDialog({
  recommendation,
  onClose,
  onDismissed,
}: {
  recommendation: Recommendation | null;
  onClose: () => void;
  onDismissed?: () => void;
}) {
  const dismiss = useDismissRecommendation();
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);

  const close = () => {
    if (dismiss.isPending) return;
    setReason("");
    setError(null);
    onClose();
  };
  const confirm = async () => {
    if (!recommendation) return;
    if (!reason.trim()) {
      setError("Indiquez pourquoi cette recommandation est ignorée.");
      return;
    }
    try {
      await dismiss.mutateAsync({ id: recommendation.id, reason: reason.trim() });
      toast.success("Recommandation ignorée", { description: recommendation.product.name });
      onDismissed?.();
      close();
    } catch (failure) {
      setError(
        failure instanceof ApiError && Array.isArray(failure.errors.reason)
          ? String(failure.errors.reason[0])
          : messageOf(failure),
      );
    }
  };

  return (
    <AlertDialog open={recommendation !== null} onOpenChange={(next) => (next ? null : close())}>
      <AlertDialogContent>
        <form
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            void confirm();
          }}
          className="grid gap-4"
        >
          <AlertDialogHeader>
            <AlertDialogTitle>Ignorer la recommandation</AlertDialogTitle>
            <AlertDialogDescription>
              {recommendation
                ? `Aucune commande ne sera proposée pour « ${recommendation.product.name} » avant la prochaine analyse. Le motif reste dans l'historique.`
                : ""}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <Field data-invalid={error ? true : undefined}>
            <FieldLabel htmlFor="dismiss-reason">Motif</FieldLabel>
            <Textarea
              id="dismiss-reason"
              rows={3}
              value={reason}
              placeholder="Par exemple : produit en fin de série, commande déjà passée par téléphone"
              onChange={(event) => {
                setReason(event.target.value);
                setError(null);
              }}
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? "dismiss-reason-error" : undefined}
            />
            {error ? <FieldError id="dismiss-reason-error">{error}</FieldError> : null}
          </Field>
          <AlertDialogFooter>
            <AlertDialogCancel type="button" disabled={dismiss.isPending}>
              Retour
            </AlertDialogCancel>
            <Button type="submit" disabled={dismiss.isPending}>
              {dismiss.isPending ? <Loader2 className="animate-spin" aria-hidden /> : null}
              Ignorer la recommandation
            </Button>
          </AlertDialogFooter>
        </form>
      </AlertDialogContent>
    </AlertDialog>
  );
}
