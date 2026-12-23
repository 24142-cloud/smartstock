import { ErrorPage } from "@/components/states/error-page";

/** 404 inside the shell: a record that does not exist (`notFound()` in a page). */
export default function SignedInNotFound() {
  return (
    <ErrorPage
      code={404}
      title="Élément introuvable"
      description="Ce que vous cherchez n'existe pas ou a été supprimé. Revenez à la liste pour retrouver l'élément."
    />
  );
}
