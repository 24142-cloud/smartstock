import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { API, page } from "@/features/catalog/test-data";
import { navigation, router } from "@/test/next-navigation";
import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { AnomaliesView } from "./anomalies-view";
import { AnomalyDetailView } from "./anomaly-detail-view";
import { ProductAnomalies } from "./product-anomalies";
import { ANOMALY, ANOMALY_DETAIL } from "./test-data";

vi.mock("next/navigation", async () => ({
  ...(await import("@/test/next-navigation")),
  useParams: () => ({ id: "31" }),
}));

let requests: URL[] = [];
let reviews: unknown[] = [];

beforeEach(() => {
  requests = [];
  reviews = [];
  router.push.mockReset();
  router.replace.mockReset();
  navigation.pathname = "/anomalies";
  navigation.search = new URLSearchParams();
  server.use(
    http.get(`${API}/analytics/anomalies`, ({ request }) => {
      requests.push(new URL(request.url));
      return HttpResponse.json(page([ANOMALY]));
    }),
    http.get(`${API}/analytics/anomalies/31`, () => HttpResponse.json(ANOMALY_DETAIL)),
    http.post(`${API}/analytics/anomalies/31/review`, async ({ request }) => {
      const body = (await request.json()) as { status: string; comment: string };
      reviews.push(body);
      return HttpResponse.json({
        ...ANOMALY_DETAIL,
        status: body.status,
        status_display: "Justifiée",
        review_comment: body.comment,
        reviewed_by: { id: 2, full_name: "Ahmed Vall" },
        reviewed_at: "2026-12-22T09:00:00Z",
      });
    }),
    http.get(`${API}/products/12/movements`, () =>
      HttpResponse.json(
        page([
          {
            id: 9045,
            product: { id: 12, reference: "ALI-012", name: "Dattes Deglet Nour" },
            movement_type: "OUT",
            movement_type_display: "Sortie",
            reason: "SALE",
            reason_display: "Vente",
            quantity: 40,
            quantity_after: 18,
            occurred_at: "2026-12-21T22:14:00Z",
            supplier: null,
            purchase_order_line: null,
            created_by: { id: 2, full_name: "Ahmed Vall" },
            comment: "",
            created_at: "2026-12-21T22:14:30Z",
          },
        ]),
      ),
    ),
    http.get(`${API}/movements/authors`, () =>
      HttpResponse.json([{ id: 2, full_name: "Ahmed Vall" }]),
    ),
  );
});

describe("AnomaliesView", () => {
  it("lists the new anomalies riskiest first, with type, user, risk and score", async () => {
    renderWithProviders(<AnomaliesView />);

    const table = await screen.findByRole("table", { name: "Anomalies : nouvelles" });
    const row = (await within(table).findByText(ANOMALY.product.name)).closest("tr");
    expect(row).not.toBeNull();
    const cells = within(row as HTMLElement);
    expect(cells.getByText("Sortie anormalement élevée")).toBeInTheDocument();
    expect(cells.getByText("Ahmed Vall")).toBeInTheDocument();
    expect(cells.getByText("Risque élevé")).toBeInTheDocument();
    expect(cells.getByRole("img", { name: "Score 0,86 sur 1" })).toBeInTheDocument();
    const url = requests.at(-1);
    expect(url?.searchParams.getAll("status")).toEqual(["NEW"]);
    expect(url?.searchParams.get("ordering")).toBe("-score");
  });

  it("reads the status tab and the risk filter from the URL", async () => {
    navigation.search = new URLSearchParams("statut=justifiees&risque=HIGH&risque=MEDIUM");
    renderWithProviders(<AnomaliesView />);

    await screen.findByRole("table", { name: "Anomalies : justifiées" });
    await waitFor(() => expect(requests.length).toBeGreaterThan(0));
    const url = requests.at(-1);
    expect(url?.searchParams.getAll("status")).toEqual(["JUSTIFIED"]);
    expect(url?.searchParams.get("risk_level")).toBe("HIGH,MEDIUM");
    expect(url?.searchParams.get("ordering")).toBe("-occurred_at");
    expect(screen.getByRole("button", { name: /Risque élevé/ })).toBeInTheDocument();
  });

  it("switches tab through the URL and opens an anomaly from its row", async () => {
    const user = userEvent.setup();
    renderWithProviders(<AnomaliesView />);

    await user.click(await screen.findByRole("tab", { name: "Fausses alertes" }));
    expect(router.replace).toHaveBeenLastCalledWith("/anomalies?statut=fausses-alertes", {
      scroll: false,
    });
    await user.click(await screen.findByText("Sortie anormalement élevée"));
    expect(router.push).toHaveBeenCalledWith("/anomalies/31");
  });
});

describe("AnomalyDetailView", () => {
  it("says what happened, why, and shows the movement", async () => {
    renderWithProviders(<AnomalyDetailView />);

    expect(
      await screen.findByRole("heading", { name: "Sortie anormalement élevée" }),
    ).toBeInTheDocument();
    expect(screen.getByText(ANOMALY.explanation)).toBeInTheDocument();
    expect(screen.getByText("Score robuste de la quantité")).toBeInTheDocument();
    expect(screen.getByText("24,9")).toBeInTheDocument();
    expect(screen.getByText("seuil 3,5")).toBeInTheDocument();
    expect(screen.getByText("IsolationForest")).toBeInTheDocument();
    expect(screen.getByText("Sortie · Vente")).toBeInTheDocument();
    expect(screen.getByText("40 unités")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: ANOMALY.product.name })).toHaveAttribute(
      "href",
      "/produits/12",
    );
  });

  it("asks for a comment before marking an anomaly as justified", async () => {
    const user = userEvent.setup();
    renderWithProviders(<AnomalyDetailView />);

    await user.click(await screen.findByRole("radio", { name: /Justifiée/ }));
    await user.click(screen.getByRole("button", { name: "Marquer comme justifiée" }));
    expect(
      await screen.findByText("Le commentaire est obligatoire pour une anomalie justifiée."),
    ).toBeInTheDocument();
    expect(reviews).toEqual([]);

    await user.type(screen.getByLabelText("Commentaire"), "Commande d'un hôtel, payée.");
    await user.click(screen.getByRole("button", { name: "Marquer comme justifiée" }));
    await waitFor(() =>
      expect(reviews).toEqual([{ status: "JUSTIFIED", comment: "Commande d'un hôtel, payée." }]),
    );
  });

  it("says why the API refuses to let a user clear their own movements", async () => {
    const refusal =
      "Vous ne pouvez pas justifier ni écarter une anomalie sur vos propres mouvements : demandez à un administrateur ou à un collègue.";
    server.use(
      http.post(`${API}/analytics/anomalies/31/review`, () =>
        HttpResponse.json({ type: "permission_denied", detail: refusal }, { status: 403 }),
      ),
    );
    const user = userEvent.setup();
    renderWithProviders(<AnomalyDetailView />);

    await user.click(await screen.findByRole("radio", { name: /Fausse alerte/ }));
    await user.type(screen.getByLabelText("Commentaire"), "C'était moi.");
    await user.click(screen.getByRole("button", { name: "Marquer comme fausse alerte" }));
    expect(await screen.findByText(refusal)).toBeInTheDocument();
  });

  it("confirms without a comment and shows the API's message on its field", async () => {
    server.use(
      http.post(`${API}/analytics/anomalies/31/review`, () =>
        HttpResponse.json(
          {
            type: "validation_error",
            detail: "Données invalides.",
            errors: { comment: ["Assurez-vous que ce champ comporte au plus 1000 caractères."] },
          },
          { status: 400 },
        ),
      ),
    );
    const user = userEvent.setup();
    renderWithProviders(<AnomalyDetailView />);

    await user.click(await screen.findByRole("radio", { name: /Confirmée/ }));
    expect(screen.getByLabelText("Commentaire (facultatif)")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Marquer comme confirmée" }));
    expect(
      await screen.findByText("Assurez-vous que ce champ comporte au plus 1000 caractères."),
    ).toBeInTheDocument();
  });

  it("shows a 404 page for an unknown anomaly", async () => {
    server.use(
      http.get(`${API}/analytics/anomalies/31`, () =>
        HttpResponse.json(
          { type: "not_found", detail: "Introuvable.", errors: {} },
          { status: 404 },
        ),
      ),
    );
    renderWithProviders(<AnomalyDetailView />);
    expect(await screen.findByText("Anomalie introuvable")).toBeInTheDocument();
  });
});

describe("ProductAnomalies", () => {
  it("lists every anomaly of the product with its review status", async () => {
    renderWithProviders(<ProductAnomalies productId={12} />);

    const table = await screen.findByRole("table", { name: "Anomalies du produit" });
    expect(await within(table).findByText("Nouvelle")).toBeInTheDocument();
    const url = requests.at(-1);
    expect(url?.searchParams.getAll("product")).toEqual(["12"]);
    expect(url?.searchParams.get("ordering")).toBe("-occurred_at");
  });
});
