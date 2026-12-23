import { cn } from "@/lib/utils";

/**
 * A grouped inset list (iOS / macOS settings): a rounded white group of rows, label on
 * the left, value or control on the right, hairline separators inset from the left.
 * For settings, account, product information and short forms.
 */
export function GroupedList({
  title,
  footer,
  tone = "card",
  children,
  className,
}: {
  /** `muted`: a gray group, for a list placed inside a white card. */
  tone?: "card" | "muted";
  /** Small heading above the group (sentence case). */
  title?: string;
  /** Explanation under the group. */
  footer?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={cn("space-y-2", className)}>
      {title ? <h3 className="px-4 text-[0.8125rem] text-muted-foreground">{title}</h3> : null}
      <ul
        className={cn(
          "overflow-hidden rounded-xl",
          tone === "card" ? "bg-card shadow-card" : "bg-background",
        )}
      >
        {children}
      </ul>
      {footer ? <p className="px-4 text-xs text-muted-foreground">{footer}</p> : null}
    </section>
  );
}

/**
 * One row. Give `controlId` when the right side is a control, so the label names it;
 * otherwise the right side is shown as a muted value.
 */
export function GroupedListItem({
  label,
  description,
  controlId,
  children,
  className,
}: {
  label: React.ReactNode;
  description?: React.ReactNode;
  controlId?: string;
  children?: React.ReactNode;
  className?: string;
}) {
  const Label = controlId ? "label" : "span";
  return (
    <li
      className={cn(
        "relative flex min-h-11 items-center justify-between gap-4 px-4 py-2.5",
        // Hairline separator inset from the left edge, as in iOS lists.
        "before:absolute before:top-0 before:right-0 before:left-4 before:h-px before:bg-border first:before:hidden",
        className,
      )}
    >
      <div className="min-w-0 space-y-0.5">
        <Label htmlFor={controlId} className="block text-sm">
          {label}
        </Label>
        {description ? <p className="text-xs text-muted-foreground">{description}</p> : null}
      </div>
      {children !== undefined ? (
        <div
          className={cn(
            "flex shrink-0 items-center gap-2 text-sm",
            !controlId && "text-muted-foreground",
          )}
        >
          {children}
        </div>
      ) : null}
    </li>
  );
}
