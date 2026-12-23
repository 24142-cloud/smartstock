import { Suspense } from "react";

import { AdminOnly } from "@/features/auth/admin-only";
import { UsersView } from "@/features/users/users-table";

export const metadata = { title: "Utilisateurs" };

export default function UsersPage() {
  return (
    <AdminOnly>
      <div className="flex flex-col gap-6">
        {/* The table state lives in the URL (read in the browser). */}
        <Suspense>
          <UsersView />
        </Suspense>
      </div>
    </AdminOnly>
  );
}
