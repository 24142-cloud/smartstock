import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { API, page } from "@/features/catalog/test-data";
import { SessionProvider, type SessionUser } from "@/lib/auth/session";
import { navigation, router } from "@/test/next-navigation";
import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { AnalysesView } from "./analyses-view";
import { formatDuration } from "./runs";
import { QUEUED_RUN, SUCCESS_RUN } from "./test-data";

vi.mock("next/navigation", () => import("@/test/next-navigation"));

const ADMIN: SessionUser = {
  id: 1,
  email: "admin@smartstock.mr",
  first_name: "Mariem",
  last_name: "Sidi",
  full_name: "Mariem Sidi",
  phone: "",
  role: "ADMIN",
  role_display: "Administrateur",
  last_login: null,
};
const MANAGER: SessionUser = {
  ...ADMIN,
  id: 2,
  full_name: "Ahmed Vall",
  role: "MANAGER",
  role_display: "Gestionnaire",
};

let posted: unknown[] = [];
let active = false;

beforeEach(() => {
  posted = [];
  active = false;
  navigation.pathname = "/analyses";
  navigation.search = new URLSearchParams();
  router.replace.mockReset();
  server.use(
    http.get(`${API}/analytics/runs`, ({ request }) => {
      const status = new URL(request.url).searchParams.get("status");
      if (status) return HttpResponse.json(page(active ? [QUEUED_RUN] : []));
      return HttpResponse.json(page(active ? [QUEUED_RUN, SUCCESS_RUN] : [SUCCESS_RUN]));
    }),
    http.get(`${API}/analytics/runs/:id`, ({ params }) =>
      HttpResponse.json(Number(params.id) === QUEUED_RUN.id ? QUEUED_RUN : SUCCESS_RUN),
    ),
    http.post(`${API}/analytics/runs`, async ({ request }) => {
      posted.push(await request.json());
      active = true;
      return HttpResponse.json(QUEUED_RUN, { status: 202 });
    }),
  );
});

function renderAs(user: SessionUser) {
  return renderWithProviders(
    <SessionProvider user={user}>
      <AnalysesView />
    </SessionProvider>,
  );
}

describe("AnalysesView", () => {
  it("lists the runs with their status, author and summary", async () => {
    renderAs(ADMIN);

    const table = await screen.findByRole("table", { name: "Historique des analyses" });
    const row = (await within(table).findByText("Toutes les analyses")).closest("tr");
    expect(row).toHaveTextContent("Terminée");
    expect(row).toHaveTextContent("Planifiée");
    expect(row).toHaveTextContent("39 s");
    expect(row).toHaveTextContent("5 produits classés : 2 A, 1 B, 2 C.");
  });

  it("lets an administrateur launch one module, then blocks a second launch", async () => {
    const user = userEvent.setup();
    renderAs(ADMIN);

    const menu = await screen.findByRole("button", { name: "Lancer un module" });
    await waitFor(() => expect(menu).toBeEnabled());
    await user.click(menu);
    await user.click(await screen.findByRole("menuitem", { name: "Classification ABC/XYZ seule" }));

    await waitFor(() => expect(posted).toEqual([{ module: "ABC_XYZ" }]));
    expect(await screen.findByText("Analyse lancée")).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Lancer toutes les analyses" })).toBeDisabled(),
    );
    expect(screen.getByRole("status")).toHaveTextContent("en attente");
  });

  it.each([
    ["Prévisions seules", "FORECAST"],
    ["Réapprovisionnement seul", "REPLENISHMENT"],
    ["Détection d'anomalies seule", "ANOMALIES"],
  ])("lets an administrateur launch « %s »", async (label, module) => {
    const user = userEvent.setup();
    renderAs(ADMIN);

    const menu = await screen.findByRole("button", { name: "Lancer un module" });
    await waitFor(() => expect(menu).toBeEnabled());
    await user.click(menu);
    await user.click(await screen.findByRole("menuitem", { name: label }));

    await waitFor(() => expect(posted).toEqual([{ module }]));
  });

  it("shows the API message when a launch is refused", async () => {
    server.use(
      http.post(`${API}/analytics/runs`, () =>
        HttpResponse.json(
          { detail: "Une analyse de ce module est déjà en cours (exécution n° 8)." },
          { status: 409 },
        ),
      ),
    );
    const user = userEvent.setup();
    renderAs(ADMIN);

    const button = await screen.findByRole("button", { name: "Lancer toutes les analyses" });
    await waitFor(() => expect(button).toBeEnabled());
    await user.click(button);

    expect(await screen.findByText("Lancement impossible")).toBeInTheDocument();
    expect(screen.getByText(/déjà en cours \(exécution n° 8\)/)).toBeInTheDocument();
  });

  it("is read-only for a gestionnaire", async () => {
    renderAs(MANAGER);

    await screen.findByRole("table", { name: "Historique des analyses" });
    expect(screen.queryByRole("button", { name: /Lancer/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /seule/ })).not.toBeInTheDocument();
  });

  it("opens the run's sheet from the URL", async () => {
    navigation.search = new URLSearchParams("execution=7");
    renderAs(MANAGER);

    const sheet = await screen.findByRole("dialog");
    expect(await within(sheet).findByText("Toutes les analyses · n° 7")).toBeInTheDocument();
    expect(within(sheet).getByText(/Classe A : 2 produits/)).toBeInTheDocument();
  });
});

describe("formatDuration", () => {
  it("reads like a person would say it", () => {
    expect(formatDuration(null)).toBe("—");
    expect(formatDuration(0.4)).toBe("< 1\u00a0s");
    expect(formatDuration(42)).toBe("42\u00a0s");
    expect(formatDuration(125)).toBe("2\u00a0min 05\u00a0s");
  });
});
