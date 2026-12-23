import { CircleAlert, RotateCw } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/** A data view that failed to load: what happened, and « Réessayer ». */
export function ErrorState({
  title = "Impossible de charger les données",
  description = "Le serveur n'a pas répondu. Vérifiez votre connexion puis réessayez.",
  onRetry,
  className,
}: {
  title?: string;
  description?: string;
  onRetry?: () => void;
  className?: string;
}) {
  return (
    <div
      role="alert"
      className={cn(
        "flex flex-col items-center justify-center gap-3 px-6 py-12 text-center",
        className,
      )}
    >
      <span className="flex size-10 items-center justify-center rounded-lg border border-destructive/20 bg-destructive/10 text-destructive">
        <CircleAlert className="size-5" strokeWidth={1.75} aria-hidden />
      </span>
      <div className="max-w-sm space-y-1">
        <p className="text-sm font-medium">{title}</p>
        <p className="text-sm text-muted-foreground">{description}</p>
      </div>
      {onRetry ? (
        <Button variant="outline" onClick={onRetry} className="mt-1">
          <RotateCw strokeWidth={1.75} aria-hidden />
          Réessayer
        </Button>
      ) : null}
    </div>
  );
}
