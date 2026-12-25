import { ClassBadge } from "@/components/status-badge";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { EMPTY } from "@/lib/format";

export type AbcClass = "A" | "B" | "C";
export type XyzClass = "X" | "Y" | "Z";

export const ABC_CLASSES: AbcClass[] = ["A", "B", "C"];
export const XYZ_CLASSES: XyzClass[] = ["X", "Y", "Z"];

/** What a class letter means, in plain French (tooltips, matrix headers, filters). */
export const ABC_MEANING: Record<AbcClass, string> = {
  A: "forte valeur consommée",
  B: "valeur consommée intermédiaire",
  C: "faible valeur consommée",
};
export const XYZ_MEANING: Record<XyzClass, string> = {
  X: "demande régulière",
  Y: "demande variable",
  Z: "demande irrégulière ou nulle",
};

export const ABC_OPTIONS = ABC_CLASSES.map((value) => ({
  value,
  label: `Classe ${value} : ${ABC_MEANING[value]}`,
}));
export const XYZ_OPTIONS = XYZ_CLASSES.map((value) => ({
  value,
  label: `Classe ${value} : ${XYZ_MEANING[value]}`,
}));

/** « Classe AX : forte valeur consommée (A) et demande régulière (X). » */
export function cellMeaning(abc: string, xyz: string): string {
  const value = ABC_MEANING[abc as AbcClass];
  const regularity = XYZ_MEANING[xyz as XyzClass];
  if (!value || !regularity) return `Classe ${abc}${xyz}.`;
  return `Classe ${abc}${xyz} : ${value} (${abc}) et ${regularity} (${xyz}).`;
}

/** The ABC/XYZ cell as a neutral mono pill, explained in a tooltip; « — » before a run. */
export function ClassCell({
  abc,
  xyz,
  className,
}: {
  abc: string | null | undefined;
  xyz: string | null | undefined;
  className?: string;
}) {
  if (!abc || !xyz) {
    return (
      <span className="text-muted-foreground" title="Pas encore classé">
        {EMPTY}
      </span>
    );
  }
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <button
          type="button"
          aria-label={cellMeaning(abc, xyz)}
          className="cursor-help rounded-full outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <ClassBadge value={`${abc}${xyz}`} className={className} />
        </button>
      </TooltipTrigger>
      <TooltipContent className="max-w-72 text-pretty">{cellMeaning(abc, xyz)}</TooltipContent>
    </Tooltip>
  );
}
