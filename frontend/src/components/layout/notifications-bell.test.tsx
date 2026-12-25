import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, it, vi } from "vitest";

import { NOTIFICATIONS_INTERVAL, useNotificationSummary } from "@/features/alerts/api";
import { API } from "@/features/catalog/test-data";
import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { NotificationsBell, type Notification } from "./notifications-bell";

vi.mock("next/navigation", () => import("@/test/next-navigation"));

const ITEM: Notification = {
  id: "ALERT-77",
  title: "Stock faible",
  description: "Riz parfumé 5 kg : 42 unités (seuil 50).",
  occurredAt: "2026-12-21T16:30:00Z",
  href: "/produits/12",
  tone: "warning",
};

afterEach(() => vi.useRealTimers());

describe("NotificationsBell", () => {
  it("adds the anomalies to the open alerts and says what the total is made of", async () => {
    const user = userEvent.setup();
    render(<NotificationsBell notifications={[ITEM]} alertCount={7} anomalyCount={2} />);

    const bell = screen.getByRole("button", { name: "Notifications, 9 non traitées" });
    await user.click(bell);

    expect(await screen.findByText("9 non traitées")).toBeInTheDocument();
    expect(screen.getByText("7 alertes ouvertes · 2 anomalies à risque élevé")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Riz parfumé 5 kg : 42 unités/ })).toHaveAttribute(
      "href",
      "/produits/12",
    );
    expect(screen.getByRole("link", { name: "Voir les alertes" })).toHaveAttribute(
      "href",
      "/alertes",
    );
    expect(screen.getByRole("link", { name: "Voir les anomalies" })).toHaveAttribute(
      "href",
      "/anomalies",
    );
  });

  it("says when there is nothing to handle", async () => {
    const user = userEvent.setup();
    render(<NotificationsBell notifications={[]} alertCount={0} />);

    await user.click(screen.getByRole("button", { name: "Notifications" }));
    expect(
      await screen.findByText("Aucune alerte ouverte ni anomalie à risque élevé."),
    ).toBeInTheDocument();
  });

  it("asks notifications/summary/ again every 60 s", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let calls = 0;
    server.use(
      http.get(`${API}/notifications/summary`, () => {
        calls += 1;
        return HttpResponse.json({
          open_alerts_count: calls,
          out_of_stock_count: 0,
          low_stock_count: calls,
          new_high_risk_anomalies_count: 0,
          items: [],
        });
      }),
    );
    function Count() {
      const summary = useNotificationSummary();
      return <p>{summary.data ? `${summary.data.open_alerts_count} ouvertes` : "…"}</p>;
    }
    renderWithProviders(<Count />);

    expect(await screen.findByText("1 ouvertes")).toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(NOTIFICATIONS_INTERVAL - 1_000));
    expect(calls).toBe(1);
    await act(() => vi.advanceTimersByTimeAsync(1_000));
    await waitFor(() => expect(screen.getByText("2 ouvertes")).toBeInTheDocument());
  });
});
