import { PageHeader } from "@/components/page-header";
import { AdminOnly } from "@/features/auth/admin-only";
import { CreateUserForm } from "@/features/users/user-form";

export const metadata = { title: "Nouvel utilisateur" };

export default function NewUserPage() {
  return (
    <AdminOnly>
      <div className="flex flex-col gap-6">
        <PageHeader
          title="Nouvel utilisateur"
          description="Créez le compte, choisissez le rôle et communiquez le mot de passe initial."
          breadcrumbs={[
            { label: "Utilisateurs", href: "/utilisateurs" },
            { label: "Nouvel utilisateur" },
          ]}
        />
        <CreateUserForm />
      </div>
    </AdminOnly>
  );
}
