import { Suspense } from "react";

import { Skeleton } from "@/components/ui/skeleton";
import { getCurrentUser } from "@/lib/api/server";

import { SignedInShell } from "./signed-in-shell";

/** Every page behind the session: `proxy.ts` has checked the cookies, Django the token. */
export default function SignedInLayout({ children }: LayoutProps<"/">) {
  return (
    // The session is read per request: the shell streams in behind a same-size skeleton.
    <Suspense fallback={<ShellSkeleton />}>
      <Session>{children}</Session>
    </Suspense>
  );
}

async function Session({ children }: { children: React.ReactNode }) {
  const user = await getCurrentUser();
  return <SignedInShell user={user}>{children}</SignedInShell>;
}

/** Sidebar, top bar and a page header in their final sizes: no layout shift. */
function ShellSkeleton() {
  return (
    <div className="flex min-h-dvh w-full" aria-busy="true">
      <div className="hidden w-sidebar shrink-0 border-r border-sidebar-border lg:block">
        <div className="flex h-topbar items-center px-4">
          <Skeleton className="h-8 w-36 rounded-full" />
        </div>
        <div className="space-y-2 px-3 py-2">
          {Array.from({ length: 4 }, (_, index) => (
            <Skeleton key={index} className="h-10 rounded-full" />
          ))}
        </div>
      </div>
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="h-topbar border-b border-border" />
        <div className="mx-auto w-full max-w-content space-y-6 px-4 py-6 md:px-8 md:py-8">
          <Skeleton className="h-10 w-64" />
          <Skeleton className="h-64 rounded-xl" />
        </div>
      </div>
    </div>
  );
}
