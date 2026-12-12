"use client";

import { useActionState } from "react";

import { signIn } from "@/app/login/actions";
import { buttonPrimary } from "@/components/ui";

const field =
  "w-full rounded-xl border border-stone-300 bg-white px-3 py-2.5 text-base dark:border-stone-700 dark:bg-stone-900";

export function LoginForm() {
  const [error, action, pending] = useActionState(signIn, null);
  return (
    <form action={action} className="flex flex-col gap-4">
      <label className="flex flex-col gap-1 text-sm">
        Correo
        <input name="email" type="email" autoComplete="username" required className={field} />
      </label>
      <label className="flex flex-col gap-1 text-sm">
        Contraseña
        <input
          name="password"
          type="password"
          autoComplete="current-password"
          required
          className={field}
        />
      </label>
      {error && (
        <p role="alert" className="text-sm text-red-700 dark:text-red-300">
          {error}
        </p>
      )}
      <button disabled={pending} className={`${buttonPrimary} justify-center py-3`}>
        {pending ? "Entrando…" : "Entrar"}
      </button>
    </form>
  );
}
