"use client";

import { useParams } from "next/navigation";

import { PageHeader } from "@/components/page-header";
import { ErrorPage } from "@/components/states/error-page";
import { ErrorState } from "@/components/states/error-state";
import { AccountStatusBadge } from "@/components/status-badge";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError } from "@/lib/api/client";

import { useUser } from "./api";
import { EditUserForm } from "./user-form";

const CRUMBS = [{ label: "Utilisateurs", href: "/utilisateurs" }, { label: "Modifier" }];

/** Header and two form sections in their final sizes. */
export function EditUserSkeleton() {
  return (
    <div className="flex flex-col gap-6" aria-busy="true">
      <div className="space-y-3">
        <Skeleton className="h-4 w-40" />
        <Skeleton className="h-10 w-72" />
        <Skeleton className="h-5 w-56" />
      </div>
      <Skeleton className="h-130 rounded-xl" />
    </div>
  );
}

export function EditUserView() {
  const { id } = useParams<{ id: string }>();
  const userId = /^\d+$/.test(id) ? Number(id) : null;
  const query = useUser(userId);

  if (userId === null || (query.error instanceof ApiError && query.error.status === 404)) {
    return (
      <ErrorPage
        code={404}
        title="Utilisateur introuvable"
        description="Ce compte n'existe pas. Revenez à la liste des utilisateurs pour le retrouver."
        action={{ label: "Voir les utilisateurs", href: "/utilisateurs" }}
      />
    );
  }
  if (query.isPending) return <EditUserSkeleton />;
  if (query.isError) {
    return (
      <div className="rounded-xl bg-card shadow-card">
        <ErrorState onRetry={() => void query.refetch()} />
      </div>
    );
  }

  const user = query.data;
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={user.full_name}
        description={
          <span className="inline-flex flex-wrap items-center gap-2">
            {user.email} <AccountStatusBadge active={user.is_active} />
          </span>
        }
        breadcrumbs={CRUMBS}
      />
      <EditUserForm user={user} />
    </div>
  );
}
