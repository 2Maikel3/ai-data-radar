"use client";

import { useEffect, useState } from "react";

import { ErrorBanner, errorMessage } from "@/components/ui";
import { fetchTrends, type Trend } from "@/lib/api";

const TYPE_LABELS: Record<string, string> = {
  model: "Modelo",
  library: "Librería",
  company: "Empresa",
  technique: "Técnica",
  database: "Base de datos",
  tool: "Herramienta",
};

const PERIODS = [
  { days: 7, label: "7 días" },
  { days: 14, label: "14 días" },
  { days: 30, label: "30 días" },
];

export function TrendsPanel({ onSearch }: { onSearch: (term: string) => void }) {
  const [days, setDays] = useState(7);
  const [trends, setTrends] = useState<Trend[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchTrends(days, controller.signal)
      .then((result) => {
        setTrends(result);
        setError(null);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(errorMessage(e));
      });
    return () => controller.abort();
  }, [days]);

  const max = Math.max(1, ...(trends ?? []).map((t) => t.current));

  return (
    <section className="mx-auto max-w-3xl space-y-6">
      <div>
        <h2 className="text-2xl font-bold tracking-tight">Tendencias</h2>
        <p className="mt-1 text-stone-600 dark:text-stone-400">
          Modelos, librerías, empresas y técnicas más mencionados en los títulos y resúmenes de los últimos días, frente al periodo anterior. Son recuentos de documentos, sin IA.
        </p>
      </div>

      <div role="group" aria-label="Periodo" className="flex w-fit overflow-hidden rounded-lg border border-stone-200 bg-white text-sm dark:border-stone-800 dark:bg-stone-900">
        {PERIODS.map((p) => (
          <button
            key={p.days}
            onClick={() => {
              setTrends(null);
              setDays(p.days);
            }}
            aria-pressed={days === p.days}
            className={`px-3.5 py-2 transition ${
              days === p.days
                ? "bg-stone-900 font-medium text-white dark:bg-stone-100 dark:text-stone-900"
                : "text-stone-600 hover:bg-stone-100 dark:text-stone-400 dark:hover:bg-stone-800"
            }`}
          >
            {p.label}
          </button>
        ))}
      </div>

      {error && <ErrorBanner>{error}</ErrorBanner>}

      {trends === null && !error ? (
        <p className="text-stone-500">Calculando…</p>
      ) : trends && trends.length === 0 ? (
        <p className="rounded-2xl border border-dashed border-stone-300 p-8 text-center text-stone-500 dark:border-stone-700">
          Aún no hay menciones en este periodo.
        </p>
      ) : (
        <ol className="space-y-3">
          {trends?.map((t) => (
            <li
              key={t.name}
              className="rounded-2xl border border-stone-200 bg-white p-4 dark:border-stone-800 dark:bg-stone-900"
            >
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <button
                  onClick={() => onSearch(t.name)}
                  className="text-lg font-semibold hover:text-indigo-600 hover:underline dark:hover:text-indigo-300"
                  title="Ver todos los documentos que lo mencionan"
                >
                  {t.name}
                </button>
                <span className="text-sm text-stone-500">
                  {TYPE_LABELS[t.entity_type] ?? t.entity_type} ·{" "}
                  <strong className="text-stone-800 dark:text-stone-200">{t.current}</strong>{" "}
                  {t.current === 1 ? "documento" : "documentos"}{" "}
                  {t.is_new ? (
                    <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-xs font-medium text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200">
                      nuevo
                    </span>
                  ) : t.delta !== 0 ? (
                    <span className={t.delta > 0 ? "text-emerald-600" : "text-rose-600"}>
                      {t.delta > 0 ? "▲" : "▼"} {Math.abs(t.delta)} vs periodo anterior
                    </span>
                  ) : (
                    <span>= periodo anterior</span>
                  )}
                </span>
              </div>
              <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-stone-100 dark:bg-stone-800">
                <div
                  className="h-full rounded-full bg-indigo-500"
                  style={{ width: `${(t.current / max) * 100}%` }}
                />
              </div>
              <ul className="mt-3 space-y-1 text-sm">
                {t.examples.map((e) => (
                  <li key={e.id} className="truncate">
                    {e.url ? (
                      <a href={e.url} target="_blank" rel="noopener noreferrer" className="text-stone-700 hover:text-indigo-600 hover:underline dark:text-stone-300">
                        {e.title}
                      </a>
                    ) : (
                      e.title
                    )}
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
