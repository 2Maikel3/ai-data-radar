import { BottomNav } from "@/components/BottomNav";
import { ThemeToggle } from "@/components/ThemeToggle";
import { Icon } from "@/components/ui";
import { signOut } from "@/app/login/actions";
import { ownerClient } from "@/lib/session";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const { owner, email } = await ownerClient();
  return (
    <div className="mx-auto min-h-dvh max-w-2xl">
      <header className="sticky top-0 z-10 flex items-center gap-2 border-b border-stone-200 bg-background/95 px-4 py-2 backdrop-blur dark:border-stone-800">
        <Icon name="radar" className="h-6 w-6 text-indigo-600 dark:text-indigo-300" />
        <span className="font-semibold">AI &amp; Data Radar</span>
        <span className="ml-auto" />
        <ThemeToggle />
        <form action={signOut}>
          <button
            aria-label="Cerrar sesión"
            title={email ? `Cerrar sesión (${email})` : "Cerrar sesión"}
            className="rounded-lg p-2 text-stone-500 hover:bg-stone-200 dark:text-stone-400 dark:hover:bg-stone-800"
          >
            <Icon name="logout" className="h-5 w-5" />
          </button>
        </form>
      </header>
      <main className="pb-nav px-4 pt-4">
        {owner ? (
          children
        ) : (
          <p
            role="alert"
            className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-amber-900 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-100"
          >
            Esta cuenta no es la propietaria del radar, así que no puede ver datos.
          </p>
        )}
      </main>
      <BottomNav />
    </div>
  );
}
