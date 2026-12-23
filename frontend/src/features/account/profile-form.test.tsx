import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import type { SessionUser } from "@/lib/auth/session";
import { router } from "@/test/next-navigation";
import { renderWithProviders } from "@/test/render";
import { server } from "@/test/server";

import { PasswordForm } from "./password-form";
import { ProfileForm } from "./profile-form";

vi.mock("next/navigation", () => import("@/test/next-navigation"));

const USER: SessionUser = {
  id: 2,
  email: "gestionnaire@smartstock.mr",
  first_name: "Ahmed",
  last_name: "Vall",
  full_name: "Ahmed Vall",
  phone: "+22236000002",
  role: "MANAGER",
  role_display: "Gestionnaire de stock",
  last_login: null,
};

describe("ProfileForm", () => {
  it("sends the phone without spaces and refreshes the shell", async () => {
    let sent: unknown;
    server.use(
      http.patch("http://localhost:3000/api/backend/auth/me", async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json({ ...USER, phone: "+22245112233" });
      }),
    );
    const user = userEvent.setup();
    renderWithProviders(<ProfileForm user={USER} />);

    const phone = screen.getByLabelText("Téléphone");
    await user.clear(phone);
    await user.type(phone, "+222 45 11 22 33");
    await user.click(screen.getByRole("button", { name: "Enregistrer le profil" }));

    await waitFor(() => expect(router.refresh).toHaveBeenCalled());
    expect(sent).toEqual({ first_name: "Ahmed", last_name: "Vall", phone: "+22245112233" });
  });

  it("refuses a phone that is not Mauritanian before calling the API", async () => {
    const user = userEvent.setup();
    renderWithProviders(<ProfileForm user={USER} />);

    const phone = screen.getByLabelText("Téléphone");
    await user.clear(phone);
    await user.type(phone, "0612345678");
    await user.click(screen.getByRole("button", { name: "Enregistrer le profil" }));

    expect(
      await screen.findByText("Saisissez un numéro au format +222 suivi de 8 chiffres."),
    ).toBeInTheDocument();
    expect(phone).toHaveAttribute("aria-invalid", "true");
  });

  it("puts the API's field errors on the right field", async () => {
    server.use(
      http.patch("http://localhost:3000/api/backend/auth/me", () =>
        HttpResponse.json(
          {
            type: "validation_error",
            detail: "Certaines données sont invalides.",
            errors: { last_name: ["Ce nom est trop long pour le registre."] },
          },
          { status: 400 },
        ),
      ),
    );
    const user = userEvent.setup();
    renderWithProviders(<ProfileForm user={USER} />);

    await user.type(screen.getByLabelText("Nom"), "-Ould");
    await user.click(screen.getByRole("button", { name: "Enregistrer le profil" }));

    expect(await screen.findByText("Ce nom est trop long pour le registre.")).toBeInTheDocument();
    expect(screen.getByLabelText("Nom")).toHaveAttribute("aria-invalid", "true");
    expect(screen.queryByRole("alert")).toBeNull();
  });
});

describe("PasswordForm", () => {
  it("checks the confirmation before calling the API", async () => {
    const user = userEvent.setup();
    renderWithProviders(<PasswordForm />);

    await user.type(screen.getByLabelText("Mot de passe actuel"), "ancien-secret");
    await user.type(screen.getByLabelText("Nouveau mot de passe"), "Nouveau-secret-2027");
    await user.type(screen.getByLabelText("Confirmer le mot de passe"), "Nouveau-secret-2028");
    await user.click(screen.getByRole("button", { name: "Changer le mot de passe" }));

    expect(
      await screen.findByText("Les deux mots de passe ne correspondent pas."),
    ).toBeInTheDocument();
  });

  it("shows a wrong current password on its field", async () => {
    server.use(
      http.post("http://localhost:3000/api/auth/change-password", () =>
        HttpResponse.json(
          {
            type: "validation_error",
            detail: "Certaines données sont invalides.",
            errors: { current_password: ["Le mot de passe actuel est incorrect."] },
          },
          { status: 400 },
        ),
      ),
    );
    const user = userEvent.setup();
    renderWithProviders(<PasswordForm />);

    await user.type(screen.getByLabelText("Mot de passe actuel"), "faux-secret");
    await user.type(screen.getByLabelText("Nouveau mot de passe"), "Nouveau-secret-2027");
    await user.type(screen.getByLabelText("Confirmer le mot de passe"), "Nouveau-secret-2027");
    await user.click(screen.getByRole("button", { name: "Changer le mot de passe" }));

    expect(await screen.findByText("Le mot de passe actuel est incorrect.")).toBeInTheDocument();
    expect(screen.getByLabelText("Mot de passe actuel")).toHaveAttribute("aria-invalid", "true");
  });
});
