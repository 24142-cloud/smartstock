/**
 * Display formatting for the whole app: French (fr-FR) conventions, MRU currency and the
 * business time zone (Africa/Nouakchott). Components never format numbers or dates
 * themselves — they call these helpers so every screen looks the same.
 *
 * The API sends money as decimal strings ("1234.50") and dates as ISO 8601 strings;
 * every helper accepts those as they come.
 */

export const LOCALE = "fr-FR";
export const TIME_ZONE = "Africa/Nouakchott";
export const CURRENCY = "MRU";

/** Placeholder shown for a missing value (null, undefined or unparsable). */
export const EMPTY = "—";

type NumericInput = number | string | null | undefined;
type DateInput = Date | string | number | null | undefined;

/** U+00A0, the space every helper puts between groups of digits and before units. */
export const NBSP = "\u00a0";

/**
 * fr-FR Intl output uses a narrow no-break space (U+202F) for thousands and before « % »;
 * Plus Jakarta Sans has no glyph for it, so "1 800" would render "1800". Every helper
 * returns a regular no-break space instead, on screen and on charts alike.
 */
function spaced(text: string): string {
  return text.replaceAll("\u202f", NBSP);
}

function toNumber(value: NumericInput): number | null {
  if (value === null || value === undefined || value === "") return null;
  const number = typeof value === "number" ? value : Number(value);
  return Number.isFinite(number) ? number : null;
}

function toDate(value: DateInput): Date | null {
  if (value === null || value === undefined || value === "") return null;
  const date = value instanceof Date ? value : new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

// Intl formatters are costly to build: create each one once.
const integerFormat = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0 });
const decimalFormat = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 2 });
const amountFormat = new Intl.NumberFormat(LOCALE, {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const oneDecimalFormat = new Intl.NumberFormat(LOCALE, {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});
const ratioFormat = new Intl.NumberFormat(LOCALE, {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const currencyFormat = new Intl.NumberFormat(LOCALE, {
  style: "currency",
  currency: CURRENCY,
  currencyDisplay: "code",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const wholeCurrencyFormat = new Intl.NumberFormat(LOCALE, {
  style: "currency",
  currency: CURRENCY,
  currencyDisplay: "code",
  maximumFractionDigits: 0,
});
const compactCurrencyFormat = new Intl.NumberFormat(LOCALE, {
  style: "currency",
  currency: CURRENCY,
  currencyDisplay: "code",
  notation: "compact",
  minimumFractionDigits: 0,
  maximumFractionDigits: 1,
});
const percentFormat = new Intl.NumberFormat(LOCALE, {
  style: "percent",
  maximumFractionDigits: 1,
});
const dateFormat = new Intl.DateTimeFormat(LOCALE, {
  timeZone: TIME_ZONE,
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
});
const longDateFormat = new Intl.DateTimeFormat(LOCALE, {
  timeZone: TIME_ZONE,
  day: "numeric",
  month: "long",
  year: "numeric",
});
const dateTimeFormat = new Intl.DateTimeFormat(LOCALE, {
  timeZone: TIME_ZONE,
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});
const timeFormat = new Intl.DateTimeFormat(LOCALE, {
  timeZone: TIME_ZONE,
  hour: "2-digit",
  minute: "2-digit",
});
const relativeFormat = new Intl.RelativeTimeFormat(LOCALE, { numeric: "auto" });

/** 1234.5 → "1 234,5" (at most 2 decimals; no-break spaces). */
export function formatNumber(value: NumericInput): string {
  const number = toNumber(value);
  return number === null ? EMPTY : spaced(decimalFormat.format(number));
}

/** An amount without its currency (named in the column header): "1234.5" → "1 234,50", a true minus sign. */
export function formatAmount(value: NumericInput): string {
  const number = toNumber(value);
  return number === null ? EMPTY : spaced(amountFormat.format(number)).replace("-", "\u2212");
}

/** Exactly one decimal (turnover, average stock): "2.45" → "2,5". */
export function formatOneDecimal(value: NumericInput): string {
  const number = toNumber(value);
  return number === null ? EMPTY : spaced(oneDecimalFormat.format(number));
}

/** A ratio with two decimals (coefficient of variation): 0.4 → "0,40". */
export function formatRatio(value: NumericInput): string {
  const number = toNumber(value);
  return number === null ? EMPTY : spaced(ratioFormat.format(number));
}

/** A stock quantity, always whole: 1250 → "1 250"; with a unit: "1 250 unités". */
export function formatQuantity(value: NumericInput, unit?: string): string {
  const number = toNumber(value);
  if (number === null) return EMPTY;
  const text = spaced(integerFormat.format(number));
  return unit ? `${text}${NBSP}${unit}` : text;
}

/** "1234.5" → "1 234,50 MRU". */
export function formatCurrency(value: NumericInput): string {
  const number = toNumber(value);
  return number === null ? EMPTY : spaced(currencyFormat.format(number));
}

/** Totals where centimes are noise (stock value in tables): 211600.4 → "211 600 MRU". */
export function formatWholeCurrency(value: NumericInput): string {
  const number = toNumber(value);
  return number === null ? EMPTY : spaced(wholeCurrencyFormat.format(number));
}

/** Large amounts for KPI cards: 1250000 → "1,3 M MRU". */
export function formatCompactCurrency(value: NumericInput): string {
  const number = toNumber(value);
  return number === null ? EMPTY : spaced(compactCurrencyFormat.format(number));
}

/** A ratio between 0 and 1: 0.8125 → "81,3 %". */
export function formatPercent(value: NumericInput): string {
  const number = toNumber(value);
  return number === null ? EMPTY : spaced(percentFormat.format(number));
}

/** "2026-03-12T10:30:00Z" → "12/03/2026" (calendar day in Nouakchott). */
export function formatDate(value: DateInput): string {
  const date = toDate(value);
  return date === null ? EMPTY : spaced(dateFormat.format(date));
}

/** "2026-03-12" → "12 mars 2026". */
export function formatLongDate(value: DateInput): string {
  const date = toDate(value);
  return date === null ? EMPTY : spaced(longDateFormat.format(date));
}

/** "2026-03-12T10:30:00Z" → "12/03/2026 10:30". */
export function formatDateTime(value: DateInput): string {
  const date = toDate(value);
  return date === null ? EMPTY : spaced(dateTimeFormat.format(date).replace(", ", " "));
}

/** "2026-03-12T10:30:00Z" → "10:30". */
export function formatTime(value: DateInput): string {
  const date = toDate(value);
  return date === null ? EMPTY : spaced(timeFormat.format(date));
}

const RELATIVE_UNITS: ReadonlyArray<[Intl.RelativeTimeFormatUnit, number]> = [
  ["year", 365 * 24 * 3600],
  ["month", 30 * 24 * 3600],
  ["week", 7 * 24 * 3600],
  ["day", 24 * 3600],
  ["hour", 3600],
  ["minute", 60],
];

/**
 * Time from now in words: "il y a 5 minutes", "hier", "dans 3 jours", "à l'instant".
 * `now` is a parameter so the result is testable and identical across a render.
 */
export function formatRelative(value: DateInput, now: Date = new Date()): string {
  const date = toDate(value);
  if (date === null) return EMPTY;
  const seconds = Math.round((date.getTime() - now.getTime()) / 1000);
  if (Math.abs(seconds) < 45) return "à l'instant";
  for (const [unit, size] of RELATIVE_UNITS) {
    if (Math.abs(seconds) >= size) {
      return spaced(relativeFormat.format(Math.round(seconds / size), unit));
    }
  }
  return spaced(relativeFormat.format(Math.round(seconds / 60), "minute"));
}

/**
 * A count with its noun (and adjective) agreed: « Aucun produit », « 1 produit archivé »,
 * « 12 catégories archivées ». French plurals here only add an « s ».
 */
export function countLabel(count: number, noun: string, adjective = "", feminine = false): string {
  const s = count > 1 ? "s" : "";
  const words = `${noun}${s}${adjective ? ` ${adjective}${s}` : ""}`;
  if (count === 0)
    return `${feminine ? "Aucune" : "Aucun"} ${noun}${adjective ? ` ${adjective}` : ""}`;
  return `${formatNumber(count)} ${words}`;
}

/** « +22245257710 » → « +222 45 25 77 10 » (no-break spaces); other values as they are. */
export function formatPhone(value: string | null | undefined): string {
  if (!value) return EMPTY;
  const match = /^\+222(\d{2})(\d{2})(\d{2})(\d{2})$/.exec(value);
  return match ? ["+222", ...match.slice(1)].join(NBSP) : value;
}

// ─── Business time zone ───────────────────────────────────────────────

const zonedPartsFormat = new Intl.DateTimeFormat("en-CA", {
  timeZone: TIME_ZONE,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

/** The calendar day and the time of `date` in the business time zone. */
export function zonedParts(date: Date): { day: string; time: string } {
  const parts = Object.fromEntries(
    zonedPartsFormat.formatToParts(date).map((part) => [part.type, part.value]),
  );
  return {
    day: `${parts.year}-${parts.month}-${parts.day}`,
    time: `${parts.hour}:${parts.minute}`,
  };
}

/** Minutes the business time zone is ahead of UTC at the instant `utc`. */
function zoneOffsetMinutes(utc: number): number {
  const { day, time } = zonedParts(new Date(utc));
  return (Date.parse(`${day}T${time}:00Z`) - Math.floor(utc / 60_000) * 60_000) / 60_000;
}

/**
 * « 2026-12-22 » + « 14:05 » read in the business time zone → the instant, as an ISO
 * string for the API (whatever the browser's own time zone is).
 */
export function fromZonedParts(day: string, time: string): string {
  const asUtc = Date.parse(`${day}T${time}:00Z`);
  return new Date(asUtc - zoneOffsetMinutes(asUtc) * 60_000).toISOString();
}
