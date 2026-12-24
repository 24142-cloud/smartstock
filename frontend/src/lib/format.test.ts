import { describe, expect, it } from "vitest";

import {
  countLabel,
  EMPTY,
  formatCompactCurrency,
  formatCurrency,
  formatWholeCurrency,
  formatDate,
  formatDateTime,
  formatLongDate,
  formatNumber,
  formatPercent,
  formatPhone,
  formatQuantity,
  formatRelative,
  formatTime,
  fromZonedParts,
  zonedParts,
} from "./format";

// Thousands and units are separated by a regular no-break space (U+00A0): Plus Jakarta
// Sans has no glyph for the narrow one (U+202F) that fr-FR Intl produces.
const THIN = "\u00a0";
const NBSP = "\u00a0";

describe("numbers", () => {
  it("formats decimals with a comma and grouped thousands", () => {
    expect(formatNumber(1234.567)).toBe(`1${THIN}234,57`);
    expect(formatNumber("0.5")).toBe("0,5");
    expect(formatNumber(0)).toBe("0");
  });

  it("formats quantities as whole numbers, with an optional unit", () => {
    expect(formatQuantity(1250)).toBe(`1${THIN}250`);
    expect(formatQuantity(1250, "unités")).toBe(`1${THIN}250${NBSP}unités`);
    expect(formatQuantity(-15)).toBe("-15");
  });

  it("formats money in MRU with two decimals, from numbers or API decimal strings", () => {
    expect(formatCurrency("1234.5")).toBe(`1${THIN}234,50${NBSP}MRU`);
    expect(formatCurrency(0)).toBe(`0,00${NBSP}MRU`);
    expect(formatWholeCurrency(211600.4)).toBe(`211${THIN}600${NBSP}MRU`);
    expect(formatWholeCurrency(null)).toBe("—");
    expect(formatCurrency(-12)).toBe(`-12,00${NBSP}MRU`);
  });

  it("formats large amounts compactly for KPI cards", () => {
    expect(formatCompactCurrency(1_250_000)).toBe(`1,3${NBSP}M${NBSP}MRU`);
    expect(formatCompactCurrency(980)).toBe(`980${NBSP}MRU`);
  });

  it("formats ratios as percentages", () => {
    expect(formatPercent(0.8125)).toBe(`81,3${NBSP}%`);
    expect(formatPercent(1)).toBe(`100${NBSP}%`);
  });

  it.each([null, undefined, "", "abc", Number.NaN, Number.POSITIVE_INFINITY])(
    "shows a dash for a missing or invalid value (%s)",
    (value) => {
      expect(formatNumber(value)).toBe(EMPTY);
      expect(formatQuantity(value)).toBe(EMPTY);
      expect(formatCurrency(value)).toBe(EMPTY);
      expect(formatCompactCurrency(value)).toBe(EMPTY);
      expect(formatPercent(value)).toBe(EMPTY);
    },
  );
});

describe("dates in the Africa/Nouakchott time zone", () => {
  it("formats a calendar date as dd/mm/yyyy", () => {
    expect(formatDate("2026-03-12T10:30:00Z")).toBe("12/03/2026");
    expect(formatDate(new Date(Date.UTC(2026, 0, 5)))).toBe("05/01/2026");
  });

  it("uses Nouakchott time (UTC+0, no daylight saving) near midnight", () => {
    expect(formatDate("2026-03-12T23:30:00Z")).toBe("12/03/2026");
    expect(formatDate("2026-03-12T23:30:00-01:00")).toBe("13/03/2026");
    expect(formatDateTime("2026-07-01T00:15:00+02:00")).toBe("30/06/2026 22:15");
  });

  it("formats a long date with the French month name", () => {
    expect(formatLongDate("2026-03-12T10:00:00Z")).toBe("12 mars 2026");
  });

  it("formats date-times and times on 24 hours", () => {
    expect(formatDateTime("2026-03-12T10:05:00Z")).toBe("12/03/2026 10:05");
    expect(formatTime("2026-03-12T18:45:00Z")).toBe("18:45");
  });

  it.each([null, undefined, "", "pas une date"])("shows a dash for %s", (value) => {
    expect(formatDate(value)).toBe(EMPTY);
    expect(formatLongDate(value)).toBe(EMPTY);
    expect(formatDateTime(value)).toBe(EMPTY);
    expect(formatTime(value)).toBe(EMPTY);
    expect(formatRelative(value)).toBe(EMPTY);
  });
});

describe("relative times", () => {
  const now = new Date("2026-03-12T12:00:00Z");

  it.each([
    ["2026-03-12T11:59:30Z", "à l'instant"],
    ["2026-03-12T12:00:50Z", "dans 1 minute"],
    ["2026-03-12T11:55:00Z", "il y a 5 minutes"],
    ["2026-03-12T09:00:00Z", "il y a 3 heures"],
    ["2026-03-11T12:00:00Z", "hier"],
    ["2026-03-15T12:00:00Z", "dans 3 jours"],
    ["2026-02-26T12:00:00Z", "il y a 2 semaines"],
    ["2025-12-12T12:00:00Z", "il y a 3 mois"],
    ["2024-03-12T12:00:00Z", "il y a 2 ans"],
  ])("%s → %s", (value, expected) => {
    expect(formatRelative(value, now)).toBe(expected);
  });

  it("defaults to the current time", () => {
    expect(formatRelative(new Date())).toBe("à l'instant");
  });
});

describe("no narrow no-break space", () => {
  // U+202F renders as nothing in Plus Jakarta Sans: no helper may ever return it.
  const numbers = [0, 7, 1800, -15000, 1234.567, 1303815, 1250000, "340000.00", 0.8125];
  const dates = ["2026-03-12T10:30:00Z", "2026-12-22T23:59:00Z", new Date(2026, 0, 1)];
  const now = new Date("2026-03-12T12:00:00Z");
  const outputs = [
    ...numbers.flatMap((value) => [
      formatNumber(value),
      formatQuantity(value),
      formatQuantity(value, "j"),
      formatCurrency(value),
      formatWholeCurrency(value),
      formatCompactCurrency(value),
      formatPercent(value),
    ]),
    ...dates.flatMap((value) => [
      formatDate(value),
      formatLongDate(value),
      formatDateTime(value),
      formatTime(value),
      formatRelative(value, now),
    ]),
  ];

  it.each(outputs)("%s", (text) => {
    expect(text).not.toContain("\u202f");
  });

  it("keeps thousands visibly grouped", () => {
    expect(formatNumber(1800)).toBe("1\u00a0800");
    expect(formatCurrency(1303815)).toBe("1\u00a0303\u00a0815,00\u00a0MRU");
    expect(formatQuantity(41, "j")).toBe("41\u00a0j");
  });
});

describe("counts", () => {
  it("agrees the noun and the adjective with the count", () => {
    expect(countLabel(0, "produit")).toBe("Aucun produit");
    expect(countLabel(0, "catégorie", "archivée", true)).toBe("Aucune catégorie archivée");
    expect(countLabel(1, "fournisseur", "archivé")).toBe("1 fournisseur archivé");
    expect(countLabel(1800, "produit")).toBe("1\u00a0800 produits");
  });
});

describe("phones", () => {
  it("groups a Mauritanian number by two digits", () => {
    expect(formatPhone("+22245257710")).toBe("+222\u00a045\u00a025\u00a077\u00a010");
    expect(formatPhone("")).toBe(EMPTY);
    expect(formatPhone("+33612345678")).toBe("+33612345678");
  });
});

describe("business time zone", () => {
  it("reads the day and time in Nouakchott", () => {
    expect(zonedParts(new Date("2026-12-22T23:30:00Z"))).toEqual({
      day: "2026-12-22",
      time: "23:30",
    });
  });

  it("turns a Nouakchott day and time into the instant", () => {
    expect(fromZonedParts("2026-12-22", "14:05")).toBe("2026-12-22T14:05:00.000Z");
    expect(zonedParts(new Date(fromZonedParts("2026-01-03", "00:00")))).toEqual({
      day: "2026-01-03",
      time: "00:00",
    });
  });
});
