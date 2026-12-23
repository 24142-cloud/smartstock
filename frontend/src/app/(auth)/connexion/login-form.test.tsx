import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { navigation, router } from "@/test/next-navigation";
import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { LoginForm } from "./login-form";

vi.mock("next/navigation", () => import("@/test/next-navigation"));

const LOGIN = "http://localhost:3000/api/auth/login";

async function fill(email: string, password: string) {
  const user = userEvent.setup();
  if (email) await user.type(screen.getByLabelText("Adresse email"), email);
  if (password) await user.type(screen.getByLabelText("Mot de passe"), password);
  await user.click(screen.getByRole("button", { name: "Se connecter" }));
  return user;
}

beforeEach(() => {
  navigation.search = new URLSearchParams();
  vi.clearAllMocks();
});

describe("LoginForm", () => {
  it("shows the forgotten-password sentence and no dead link", () => {
    renderWithProviders(<LoginForm />);

    expect(
      screen.getByText("Mot de passe oublié ? Contactez votre administrateur."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("link")).toBeNull();
  });

  it("checks the fields before calling the API", async () => {
    let called = false;
    server.use(http.post(LOGIN, () => ((called = true), HttpResponse.json({}))));
    renderWithProviders(<LoginForm />);

    await fill("pas-un-email", "");

    expect(await screen.findByText("Adresse email invalide.")).toBeInTheDocument();
    expect(screen.getByText("Saisissez votre mot de passe.")).toBeInTheDocument();
    expect(called).toBe(false);
  });

  it("shows the API message on wrong credentials", async () => {
    server.use(
      http.post(LOGIN, () =>
        HttpResponse.json(
          { type: "authentication_failed", detail: "Email ou mot de passe incorrect.", errors: {} },
          { status: 401 },
        ),
      ),
    );
    renderWithProviders(<LoginForm />);

    await fill("admin@smartstock.mr", "mauvais");

    expect(await screen.findByRole("alert")).toHaveTextContent("Email ou mot de passe incorrect.");
    expect(router.replace).not.toHaveBeenCalled();
  });

  it("goes to `next` after signing in, never to another site", async () => {
    server.use(http.post(LOGIN, () => HttpResponse.json({ user: {} })));
    navigation.search = new URLSearchParams({ next: "/compte" });
    renderWithProviders(<LoginForm />);

    await fill("admin@smartstock.mr", "SmartStock-Demo-2026");

    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/compte"));
  });

  it("ignores a `next` pointing to another site", async () => {
    server.use(http.post(LOGIN, () => HttpResponse.json({ user: {} })));
    navigation.search = new URLSearchParams({ next: "//evil.example" });
    renderWithProviders(<LoginForm />);

    await fill("admin@smartstock.mr", "SmartStock-Demo-2026");

    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/"));
  });

  it("explains why the user is back on the login page", () => {
    navigation.search = new URLSearchParams({ session: "expiree" });
    renderWithProviders(<LoginForm />);

    expect(screen.getByRole("alert")).toHaveTextContent("Votre session a pris fin");
  });

  it("shows and hides the password", async () => {
    const user = userEvent.setup();
    renderWithProviders(<LoginForm />);
    const password = screen.getByLabelText("Mot de passe");

    await user.click(screen.getByRole("button", { name: "Afficher le mot de passe" }));
    expect(password).toHaveAttribute("type", "text");
    await user.click(screen.getByRole("button", { name: "Masquer le mot de passe" }));
    expect(password).toHaveAttribute("type", "password");
  });
});
