import { Suspense } from "react";

import { AuditView } from "@/features/audit/audit-view";

export const metadata = { title: "Journal" };

export default function JournalPage() {
  return (
    // The table state lives in the URL (read in the browser).
    <Suspense>
      <AuditView />
    </Suspense>
  );
}
