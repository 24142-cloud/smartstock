import { Suspense } from "react";

import { AdminOnly } from "@/features/auth/admin-only";
import { EditUserView, EditUserSkeleton } from "@/features/users/edit-user-view";

export const metadata = { title: "Modifier l'utilisateur" };

export default function EditUserPage() {
  return (
    <AdminOnly>
      <Suspense fallback={<EditUserSkeleton />}>
        <EditUserView />
      </Suspense>
    </AdminOnly>
  );
}
