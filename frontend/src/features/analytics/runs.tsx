import { StatusBadge, type BadgeTone } from "@/components/status-badge";
import { EMPTY, formatNumber } from "@/lib/format";

import { RUN_STATUSES, type AnalyticsRun, type RunStatus } from "./api";

const STATUS_TONE: Record<RunStatus, BadgeTone> = {
  QUEUED: "neutral",
  RUNNING: "info",
  SUCCESS: "success",
  FAILED: "danger",
};

/** En attente gray, En cours lavender-blue, Terminée green, Échouée coral. */
export function RunStatusBadge({ status }: { status: RunStatus }) {
  return <StatusBadge tone={STATUS_TONE[status]}>{RUN_STATUSES[status]}</StatusBadge>;
}

/** 0.4 → « < 1 s », 42 → « 42 s », 125 → « 2 min 05 s ». */
export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return EMPTY;
  if (seconds < 1) return "< 1\u00a0s";
  const whole = Math.round(seconds);
  if (whole < 60) return `${formatNumber(whole)}\u00a0s`;
  const minutes = Math.floor(whole / 60);
  const rest = String(whole % 60).padStart(2, "0");
  return `${formatNumber(minutes)}\u00a0min ${rest}\u00a0s`;
}

/** Who launched the run: a person, or the nightly schedule / the command line. */
export function triggeredByLabel(run: Pick<AnalyticsRun, "triggered_by">): string {
  return run.triggered_by?.full_name ?? "Planifiée";
}
