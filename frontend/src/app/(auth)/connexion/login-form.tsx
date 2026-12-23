"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Eye, EyeOff, Loader2 } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { FormAlert } from "@/components/form-alert";
import { FormField } from "@/components/form-field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { applyApiErrors } from "@/lib/api/form-errors";
import { postBff } from "@/lib/auth/bff";
import { SESSION_ENDED_PARAM, SESSION_ENDED_VALUE } from "@/lib/auth/constants";

const schema = z.object({
  email: z
    .string()
    .trim()
    .min(1, "Saisissez votre adresse email.")
    .pipe(z.email("Adresse email invalide.")),
  password: z.string().min(1, "Saisissez votre mot de passe."),
});

type LoginValues = z.infer<typeof schema>;

/** Only a page of this app, never another site (`//evil.com`). */
function safeNext(next: string | undefined): string {
  return next && next.startsWith("/") && !next.startsWith("//") && !next.startsWith("/\\")
    ? next
    : "/";
}

export function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const next = params.get("next") ?? undefined;
  const sessionEnded = params.get(SESSION_ENDED_PARAM) === SESSION_ENDED_VALUE;
  const [showPassword, setShowPassword] = useState(false);
  const [formError, setFormError] = useState<string | null>(
    sessionEnded ? "Votre session a pris fin. Reconnectez-vous." : null,
  );
  const { register, handleSubmit, formState, setError } = useForm<LoginValues>({
    resolver: zodResolver(schema),
    defaultValues: { email: "", password: "" },
  });
  const { errors, isSubmitting } = formState;

  const submit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      await postBff("/api/auth/login", values);
      // proxy.ts sends `/` to the user's landing page.
      router.replace(safeNext(next));
      router.refresh();
    } catch (error) {
      setFormError(applyApiErrors(error, setError, { email: "email", password: "password" }));
    }
  });

  return (
    <form onSubmit={submit} noValidate className="mt-6 flex flex-col gap-5">
      <FormAlert message={formError} />
      <FormField label="Adresse email" error={errors.email?.message}>
        {(control) => (
          <Input
            {...control}
            {...register("email")}
            type="email"
            autoComplete="username"
            inputMode="email"
            autoFocus
          />
        )}
      </FormField>
      <FormField label="Mot de passe" error={errors.password?.message}>
        {(control) => (
          <div className="relative">
            <Input
              {...control}
              {...register("password")}
              type={showPassword ? "text" : "password"}
              autoComplete="current-password"
              className="pr-11"
            />
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              className="absolute top-1/2 right-1 -translate-y-1/2"
              onClick={() => setShowPassword((shown) => !shown)}
              aria-label={showPassword ? "Masquer le mot de passe" : "Afficher le mot de passe"}
              aria-pressed={showPassword}
            >
              {showPassword ? <EyeOff strokeWidth={1.5} /> : <Eye strokeWidth={1.5} />}
            </Button>
          </div>
        )}
      </FormField>
      <p className="text-sm text-muted-foreground">
        Mot de passe oublié ? Contactez votre administrateur.
      </p>
      <Button type="submit" size="lg" className="w-full" disabled={isSubmitting}>
        {isSubmitting ? <Loader2 className="animate-spin" aria-hidden /> : null}
        {isSubmitting ? "Connexion…" : "Se connecter"}
      </Button>
    </form>
  );
}
