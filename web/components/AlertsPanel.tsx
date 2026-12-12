"use client";

import { useEffect, useState } from "react";

import { DocumentCard } from "@/components/DocumentCard";
import { ErrorBanner, errorMessage } from "@/components/ui";
import { fetchAlerts, type AlertGroup, type RadarDocument } from "@/lib/api";

const PERIODS = [
  { days: 7, label: "7 días" },
  { days: 14, label: "14 días" },
  { days: 30, label: "30 días" },
];

export function AlertsPanel({ onTopic }: { onTopic: (slug: string) => void }) {
  const [days, setDays] = useState(14);
  const [groups, setGroups] = useState<AlertGroup[] | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchAlerts(days, controller.signal)
      .then((result) => {
        setGroups(result);
        setError(null);
        setOpen((current) => current ?? result.find((g) => g.count > 0)?.name ?? null);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(errorMessage(e));
      });
    return () => controller.abort();
  }, [days]);

  function replace(updated: RadarDocument) {
    setGroups((current) =>
      current
        ? current.map((g) => ({
            ...g,
            documents: g.documents.map((d) => (d.id === updated.id ? updated : d)),
          }))
        : current,
    );
  }

  return (
    <section className="mx-auto max-w-3xl space-y-6">
      <div>
        <h2 className="text-2xl font-bold tracking-tight">Alertas</h2>
        <p className="mt-1 text-stone-600 dark:text-stone-400">
          Documentos recientes que coinciden con los temas y autores que sigues. Se editan en <code>config/alerts.toml</code>.
        </p>
      </div>

      <div role="group" aria-label="Periodo" className="flex w-fit overflow-hidden rounded-lg border border-stone-200 bg-white text-sm dark:border-stone-800 dark:bg-stone-900">
        {PERIODS.map((p) => (
          <button
            key={p.days}
            onClick={() => {
              setGroups(null);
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
      {groups === null && !error && <p className="text-stone-500">Buscando…</p>}
      {groups?.length === 0 && (
        <p className="rounded-2xl border border-dashed border-stone-300 p-8 text-center text-stone-500 dark:border-stone-700">
          No hay alertas configuradas todavía.
        </p>
      )}

      {groups?.map((group) => (
        <div key={group.name}>
          <button
            onClick={() => setOpen(open === group.name ? null : group.name)}
            aria-expanded={open === group.name}
            className="flex w-full items-center justify-between rounded-xl border border-stone-200 bg-white px-4 py-3 text-left dark:border-stone-800 dark:bg-stone-900"
          >
            <span className="font-semibold">{group.name}</span>
            <span
              className={`rounded-full px-2.5 py-0.5 text-sm ${
                group.count > 0
                  ? "bg-indigo-100 font-medium text-indigo-800 dark:bg-indigo-950 dark:text-indigo-200"
                  : "text-stone-500"
              }`}
            >
              {group.count}
            </span>
          </button>
          {open === group.name && (
            <div className="mt-3 space-y-4">
              {group.documents.length === 0 ? (
                <p className="px-1 text-sm text-stone-500">Sin coincidencias en este periodo.</p>
              ) : (
                group.documents.map((doc) => (
                  <DocumentCard key={doc.id} doc={doc} onUpdated={replace} onTopic={onTopic} />
                ))
              )}
              {group.count > group.documents.length && (
                <p className="px-1 text-sm text-stone-500">
                  Mostrando {group.documents.length} de {group.count}.
                </p>
              )}
            </div>
          )}
        </div>
      ))}
    </section>
  );
}
