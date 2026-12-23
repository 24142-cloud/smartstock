"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Loader2 } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { FormAlert } from "@/components/form-alert";
import { FormField } from "@/components/form-field";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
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
import { ApiError } from "@/lib/api/client";
import { applyApiErrors } from "@/lib/api/form-errors";

import { useDeactivateUser, useSetPassword, useUpdateUser, type User } from "./api";
import { setPasswordSchema, type SetPasswordValues } from "./schemas";

function failureMessage(error: unknown): string {
  return error instanceof ApiError
    ? error.message
    : "Une erreur inattendue est survenue. Réessayez.";
}

/**
 * Confirmation before deactivating (sessions closed, history kept) or reactivating an
 * account. The API's refusals (own account, last administrator) are shown as a toast.
 */
export function StatusDialog({ user, onClose }: { user: User | null; onClose: () => void }) {
  const deactivate = useDeactivateUser();
  const update = useUpdateUser();
  const pending = deactivate.isPending || update.isPending;
  const active = user?.is_active ?? true;

  const confirm = async () => {
    if (!user) return;
    try {
      if (active) {
        await deactivate.mutateAsync(user.id);
        toast.success("Compte désactivé", { description: user.full_name });
      } else {
        await update.mutateAsync({ id: user.id, body: { is_active: true } });
        toast.success("Compte réactivé", { description: user.full_name });
      }
      onClose();
    } catch (error) {
      toast.error(active ? "Désactivation impossible" : "Réactivation impossible", {
        description: failureMessage(error),
      });
    }
  };

  return (
    <AlertDialog open={user !== null} onOpenChange={(open) => (open ? null : onClose())}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>
            {active
              ? `Désactiver le compte de ${user?.full_name} ?`
              : `Réactiver le compte de ${user?.full_name} ?`}
          </AlertDialogTitle>
          <AlertDialogDescription>
            {active
              ? "La personne ne pourra plus se connecter et ses sessions ouvertes sont fermées. Son nom reste dans l'historique des opérations ; vous pourrez réactiver le compte."
              : "La personne pourra de nouveau se connecter avec son mot de passe actuel, avec le rôle « " +
                (user?.role_display ?? "") +
                " »."}
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel disabled={pending}>Annuler</AlertDialogCancel>
          <AlertDialogAction
            variant={active ? "destructive" : "default"}
            disabled={pending}
            onClick={(event) => {
              event.preventDefault();
              void confirm();
            }}
          >
            {pending ? <Loader2 className="animate-spin" aria-hidden /> : null}
            {active ? "Désactiver le compte" : "Réactiver le compte"}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}

const EMPTY: SetPasswordValues = { new_password: "", confirm: "" };

/** « Définir le mot de passe »: the reset path for a forgotten password. */
export function SetPasswordDialog({ user, onClose }: { user: User | null; onClose: () => void }) {
  const setPassword = useSetPassword();
  const [formError, setFormError] = useState<string | null>(null);
  const { register, handleSubmit, formState, setError, reset } = useForm<SetPasswordValues>({
    resolver: zodResolver(setPasswordSchema),
    defaultValues: EMPTY,
  });
  const { errors, isSubmitting } = formState;

  const close = () => {
    reset(EMPTY);
    setFormError(null);
    onClose();
  };

  const submit = handleSubmit(async ({ new_password }) => {
    if (!user) return;
    setFormError(null);
    try {
      await setPassword.mutateAsync({ id: user.id, new_password });
      toast.success("Mot de passe défini", {
        description: `Communiquez-le à ${user.full_name} ; ses sessions ouvertes ont été fermées.`,
      });
      close();
    } catch (error) {
      setFormError(applyApiErrors(error, setError, { new_password: "new_password" }));
    }
  });

  return (
    <Dialog open={user !== null} onOpenChange={(open) => (open ? null : close())}>
      <DialogContent className="sm:max-w-md">
        <form method="post" onSubmit={submit} noValidate className="flex flex-col gap-5">
          <DialogHeader>
            <DialogTitle>Définir le mot de passe</DialogTitle>
            <DialogDescription>
              Nouveau mot de passe de {user?.full_name} ({user?.email}). Ses sessions ouvertes
              seront fermées.
            </DialogDescription>
          </DialogHeader>
          <FormAlert message={formError} />
          <FormField
            label="Nouveau mot de passe"
            required
            description="Au moins 10 caractères."
            error={errors.new_password?.message}
          >
            {(c) => (
              <Input
                {...c}
                {...register("new_password")}
                type="password"
                autoComplete="new-password"
              />
            )}
          </FormField>
          <FormField label="Confirmer le mot de passe" required error={errors.confirm?.message}>
            {(c) => (
              <Input {...c} {...register("confirm")} type="password" autoComplete="new-password" />
            )}
          </FormField>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={close} disabled={isSubmitting}>
              Annuler
            </Button>
            <Button type="submit" disabled={isSubmitting}>
              {isSubmitting ? <Loader2 className="animate-spin" aria-hidden /> : null}
              Définir le mot de passe
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
