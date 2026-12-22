import { useQuery } from "@tanstack/react-query";
import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { server } from "@/test/server";
import { renderWithProviders } from "@/test/render";

import { makeQueryClient } from "./providers";

const HEALTH_URL = "http://localhost/api/backend/health/";

function HealthStatus() {
  const { data, isPending, isError } = useQuery({
    queryKey: ["health"],
    queryFn: async (): Promise<{ status: string }> => {
      const response = await fetch(HEALTH_URL);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      return response.json() as Promise<{ status: string }>;
    },
    retry: false,
  });
  if (isPending) return <p>Chargement…</p>;
  if (isError) return <p role="alert">Service indisponible</p>;
  return <p>État : {data.status}</p>;
}

describe("Providers", () => {
  it("renders its children", () => {
    renderWithProviders(<h1>SmartStock</h1>);

    expect(screen.getByRole("heading", { name: "SmartStock" })).toBeInTheDocument();
  });

  it("gives children a working TanStack Query client", async () => {
    server.use(http.get(HEALTH_URL, () => HttpResponse.json({ status: "ok" })));

    renderWithProviders(<HealthStatus />);

    expect(screen.getByText("Chargement…")).toBeInTheDocument();
    expect(await screen.findByText("État : ok")).toBeInTheDocument();
  });

  it("surfaces request errors to the component", async () => {
    server.use(http.get(HEALTH_URL, () => new HttpResponse(null, { status: 503 })));

    renderWithProviders(<HealthStatus />);

    expect(await screen.findByRole("alert")).toHaveTextContent("Service indisponible");
  });
});

describe("makeQueryClient", () => {
  it("applies the app-wide query defaults", () => {
    const queries = makeQueryClient().getDefaultOptions().queries;

    expect(queries).toMatchObject({ staleTime: 30_000, retry: 1, refetchOnWindowFocus: false });
  });
});
