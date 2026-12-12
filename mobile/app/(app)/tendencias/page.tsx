import Link from "next/link";

import { trends } from "@/lib/radar";
import { ownerClient } from "@/lib/session";

const PERIODS = [7, 14, 30];

export default async function TrendsPage({ searchParams }: PageProps<"/tendencias">) {
  const params = await searchParams;
  const asked = Number(Array.isArray(params.dias) ? params.dias[0] : params.dias);
  const days = PERIODS.includes(asked) ? asked : 7;
  const { supabase } = await ownerClient();
  const items = await trends(supabase, days);

  return (
    <>
      <h1 className="mb-1 text-xl font-bold">Tendencias</h1>
      <p className="mb-3 text-sm text-stone-500 dark:text-stone-400">
        Documentos que mencionan cada entidad en los últimos {days} días frente a los {days}{" "}
        anteriores.
      </p>
      <div className="mb-4 flex gap-2">
        {PERIODS.map((p) => (
          <Link
            key={p}
            href={`/tendencias?dias=${p}`}
            className={`rounded-full border px-3 py-1 text-sm ${
              p === days
                ? "border-indigo-600 bg-indigo-600 text-white"
                : "border-stone-200 bg-white dark:border-stone-800 dark:bg-stone-900"
            }`}
          >
            {p} días
          </Link>
        ))}
      </div>
      {items.length === 0 ? (
        <p className="py-10 text-center text-stone-500">Sin actividad en este periodo.</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {items.map((t) => {
            const delta = t.current - t.previous;
            const isNew = t.previous === 0;
            return (
              <li
                key={t.entityId}
                className="rounded-2xl border border-stone-200 bg-white p-4 dark:border-stone-800 dark:bg-stone-900"
              >
                <div className="flex items-baseline gap-2">
                  <h2 className="font-semibold">{t.name}</h2>
                  <span className="text-xs text-stone-500">{t.entityType}</span>
                  <span className="ml-auto text-lg font-bold">{t.current}</span>
                  <span
                    className={`text-sm ${
                      isNew || delta > 0
                        ? "text-emerald-700 dark:text-emerald-300"
                        : delta < 0
                          ? "text-red-700 dark:text-red-300"
                          : "text-stone-500"
                    }`}
                  >
                    {isNew ? "nuevo" : delta > 0 ? `+${delta}` : delta}
                  </span>
                </div>
                {t.examples.length > 0 && (
                  <ul className="mt-2 flex flex-col gap-1 text-sm">
                    {t.examples.map((e) => (
                      <li key={e.id} className="truncate">
                        {e.url ? (
                          <a
                            href={e.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-indigo-700 underline-offset-2 hover:underline dark:text-indigo-300"
                          >
                            {e.title}
                          </a>
                        ) : (
                          e.title
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </>
  );
}
