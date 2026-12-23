"use client";

import { GroupedList, GroupedListItem } from "@/components/grouped-list";
import { useSession } from "@/lib/auth/session";
import { formatDateTime } from "@/lib/format";

import { PasswordForm } from "./password-form";
import { ProfileForm } from "./profile-form";

/** The signed-in user's account: what only an administrator changes, then the two forms. */
export function AccountView() {
  const user = useSession();
  return (
    <>
      <section aria-labelledby="compte-titre" className="space-y-3">
        <h2 id="compte-titre" className="text-headline font-bold">
          Compte
        </h2>
        <GroupedList footer="L'adresse email et le rôle sont modifiés par un administrateur.">
          <GroupedListItem label="Adresse email">{user.email}</GroupedListItem>
          <GroupedListItem label="Rôle">{user.role_display}</GroupedListItem>
          <GroupedListItem label="Dernière connexion">
            <span className="tabular-nums">{formatDateTime(user.last_login)}</span>
          </GroupedListItem>
        </GroupedList>
      </section>
      {/* Remounted with the saved values once the layout reloads the session. */}
      <ProfileForm key={`${user.first_name}|${user.last_name}|${user.phone}`} user={user} />
      <PasswordForm />
    </>
  );
}
