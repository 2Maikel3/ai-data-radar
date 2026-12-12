import { LoginForm } from "@/app/login/LoginForm";
import { Icon } from "@/components/ui";

export default function LoginPage() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-sm flex-col justify-center px-6">
      <Icon name="radar" className="mb-3 h-10 w-10 text-indigo-600 dark:text-indigo-300" />
      <h1 className="mb-1 text-2xl font-bold">AI &amp; Data Radar</h1>
      <p className="mb-6 text-stone-600 dark:text-stone-400">Acceso privado.</p>
      <LoginForm />
    </main>
  );
}
