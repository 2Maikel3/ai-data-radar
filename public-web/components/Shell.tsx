import Link from "next/link";

import { ThemeToggle } from "@/components/ThemeToggle";
import { Icon } from "@/components/ui";

const NAV = [
  { href: "/", label: "Lo último" },
  { href: "/tendencias", label: "Tendencias" },
  { href: "/digest", label: "Resumen semanal" },
];

export function Shell({ children }: { children: React.ReactNode }) {
  return (
    <div className="mx-auto flex min-h-dvh max-w-2xl flex-col px-4">
      <header className="flex items-center gap-2 py-3">
        <Icon name="radar" className="h-6 w-6 text-indigo-600 dark:text-indigo-300" />
        <Link href="/" className="font-semibold">
          AI &amp; Data Radar
        </Link>
        <span className="ml-auto" />
        <ThemeToggle />
      </header>
      <nav aria-label="Secciones" className="-mx-4 mb-4 flex gap-2 overflow-x-auto border-b border-stone-200 px-4 pb-3 dark:border-stone-800">
        {NAV.map((item) => (
          <Link
            key={item.href}
            href={item.href}
            className="shrink-0 rounded-full border border-stone-200 bg-white px-3 py-1 text-sm dark:border-stone-800 dark:bg-stone-900"
          >
            {item.label}
          </Link>
        ))}
      </nav>
      <main className="flex-1 pb-8">{children}</main>
      <footer className="border-t border-stone-200 py-4 text-xs text-stone-500 dark:border-stone-800 dark:text-stone-400">
        <p>
          Radar de novedades en IA, ciencia de datos e ingeniería. Contenido de sus respectivas
          fuentes, enlazado al original: aquí solo se muestran título, enlace y un extracto breve,
          y el texto completo se lee siempre en la fuente. Los resúmenes marcados «IA» son
          interpretaciones automáticas, no el texto del autor.
        </p>
        <p className="mt-2">
          ¿Eres autor o editor y quieres que retiremos una fuente o un contenido? Abre una incidencia en{" "}
          <a
            href="https://github.com/2Maikel3/ai-data-radar/issues"
            target="_blank"
            rel="noopener noreferrer"
            className="underline underline-offset-2"
          >
            GitHub
          </a>{" "}
          y lo quitamos.
        </p>
      </footer>
    </div>
  );
}
