import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

/** A technical term with its plain-French explanation in a tooltip (« Point de commande »…). */
export function Term({
  children,
  explanation,
  className,
}: {
  children: React.ReactNode;
  explanation: string;
  className?: string;
}) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <button
          type="button"
          className={cn(
            "cursor-help rounded-sm underline decoration-muted-foreground/50 decoration-dotted underline-offset-4 outline-none focus-visible:ring-2 focus-visible:ring-ring",
            className,
          )}
        >
          {children}
        </button>
      </TooltipTrigger>
      <TooltipContent className="max-w-72 text-pretty">{explanation}</TooltipContent>
    </Tooltip>
  );
}
