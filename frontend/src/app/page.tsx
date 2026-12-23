import { redirect } from "next/navigation";

/** `/` is routed by `proxy.ts` (landing page or /connexion); this is only a fallback. */
export default function HomePage() {
  redirect("/connexion");
}
