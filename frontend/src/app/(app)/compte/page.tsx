import { PageHeader } from "@/components/page-header";
import { AccountView } from "@/features/account/account-view";

export const metadata = { title: "Mon compte" };

export default function AccountPage() {
  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-8">
      <PageHeader
        title="Mon compte"
        description="Vos informations personnelles et votre mot de passe."
      />
      <AccountView />
    </div>
  );
}
