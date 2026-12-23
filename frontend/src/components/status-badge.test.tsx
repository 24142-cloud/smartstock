import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import {
  ClassBadge,
  ORDER_STATUS,
  OrderStatusBadge,
  PRIORITY,
  PriorityBadge,
  RISK_LEVEL,
  RiskBadge,
  STOCK_STATUS,
  StockStatusBadge,
  stockStatusOf,
} from "./status-badge";

describe("status mapping (one mapping everywhere)", () => {
  it.each([
    [STOCK_STATUS.ok, "En stock", "success"],
    [STOCK_STATUS.low, "Stock faible", "warning"],
    [STOCK_STATUS.out, "Rupture", "danger"],
    [RISK_LEVEL.HIGH, "Risque élevé", "danger"],
    [RISK_LEVEL.MEDIUM, "Risque moyen", "warning"],
    [RISK_LEVEL.LOW, "Risque faible", "neutral"],
    [PRIORITY.HIGH, "Priorité haute", "danger"],
    [PRIORITY.MEDIUM, "Priorité moyenne", "warning"],
    [PRIORITY.LOW, "Priorité basse", "neutral"],
    [ORDER_STATUS.PENDING, "En attente", "info"],
    [ORDER_STATUS.PARTIALLY_RECEIVED, "Partiellement reçue", "warning"],
    [ORDER_STATUS.RECEIVED, "Reçue", "success"],
    [ORDER_STATUS.CANCELLED, "Annulée", "neutral"],
  ])("%o → %s (%s)", (entry, label, tone) => {
    expect(entry).toEqual({ label, tone });
  });
});

describe("stockStatusOf", () => {
  it.each([
    [0, 10, "out"],
    [1, 10, "low"],
    [10, 10, "low"],
    [11, 10, "ok"],
    [5, 0, "ok"],
  ] as const)("quantity %i, threshold %i → %s", (quantity, threshold, expected) => {
    expect(stockStatusOf(quantity, threshold)).toBe(expected);
  });
});

describe("badges", () => {
  it("render the French label with the tone of the mapping", () => {
    render(
      <>
        <StockStatusBadge status="low" />
        <RiskBadge level="HIGH" />
        <PriorityBadge priority="LOW" />
        <OrderStatusBadge status="PARTIALLY_RECEIVED" />
      </>,
    );

    expect(screen.getByText("Stock faible")).toHaveAttribute("data-tone", "warning");
    expect(screen.getByText("Risque élevé")).toHaveAttribute("data-tone", "danger");
    expect(screen.getByText("Priorité basse")).toHaveAttribute("data-tone", "neutral");
    expect(screen.getByText("Partiellement reçue")).toHaveAttribute("data-tone", "warning");
  });

  it("shows ABC/XYZ classes as a neutral mono badge", () => {
    render(<ClassBadge value="AX" />);

    const badge = screen.getByText("AX");
    expect(badge).toHaveAttribute("data-tone", "neutral");
    expect(badge).toHaveClass("font-mono");
  });
});
