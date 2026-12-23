import { Suspense } from "react";

import { SmartStockWordmark } from "@/components/brand/logo";

import { LoginForm } from "./login-form";

export const metadata = { title: "Connexion" };

/** Centered 400 px card on the app background: wordmark, title, the form. Nothing else. */
export default function LoginPage() {
  return (
    <main className="flex flex-1 items-center justify-center px-4 py-12">
      <div className="w-full max-w-100 space-y-6">
        <div className="flex justify-center">
          <SmartStockWordmark />
        </div>
        <div className="rounded-xl bg-card p-8 shadow-card">
          <h1 className="text-headline font-bold">Connexion</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Connectez-vous avec l&apos;adresse email de votre compte SmartStock.
          </p>
          {/* The form reads ?next= and ?session= in the browser: the page itself is static. */}
          <Suspense fallback={<div className="mt-6 h-82" />}>
            <LoginForm />
          </Suspense>
        </div>
      </div>
    </main>
  );
}
