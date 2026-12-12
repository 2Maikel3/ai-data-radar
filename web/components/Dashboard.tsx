"use client";

import { useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";

import { AlertsPanel } from "@/components/AlertsPanel";
import { AskPanel } from "@/components/AskPanel";
import { DocumentCard, TYPE_LABELS } from "@/components/DocumentCard";
import { TrendsPanel } from "@/components/TrendsPanel";
import { ThemeToggle } from "@/components/ThemeToggle";
import { ErrorBanner, Icon, buttonGhost, errorMessage } from "@/components/ui";
import {
  LIBRARY_LABELS,
  fetchCategories,
  fetchDocuments,
  fetchJobStatus,
  fetchLatestDigest,
  fetchStats,
  type CategoryCount,
  type ContentType,
  type Digest,
  type JobStatus,
  type DocumentPage,
  type LibraryStatus,
  type Stats,
} from "@/lib/api";

const PAGE_SIZE = 20;

type View = "feed" | "trends" | "alerts" | "ask" | "digest";

const VIEWS: { id: View; label: string }[] = [
  { id: "feed", label: "Radar" },
  { id: "trends", label: "Tendencias" },
  { id: "alerts", label: "Alertas" },
  { id: "ask", label: "Preguntar" },
  { id: "digest", label: "Digest" },
];

const selectClass =
  "rounded-lg border border-stone-200 bg-white px-3 py-2 text-sm text-stone-700 dark:border-stone-800 dark:bg-stone-900 dark:text-stone-300";

function relativeTime(iso: string): string {
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (minutes < 2) return "ahora mismo";
  if (minutes < 60) return `hace ${minutes} min`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `hace ${hours} h`;
  const days = Math.round(hours / 24);
  return `hace ${days} ${days === 1 ? "día" : "días"}`;
}

function Skeleton() {
  return (
    <div className="space-y-4" aria-busy="true" aria-label="Cargando">
      {[0, 1, 2].map((i) => (
        <div
          key={i}
          className="animate-pulse rounded-2xl border border-stone-200 bg-white p-6 dark:border-stone-800 dark:bg-stone-900"
        >
          <div className="mb-4 h-4 w-40 rounded bg-stone-200 dark:bg-stone-700" />
          <div className="mb-3 h-5 w-3/4 rounded bg-stone-200 dark:bg-stone-700" />
          <div className="h-4 w-full rounded bg-stone-100 dark:bg-stone-800" />
          <div className="mt-2 h-4 w-5/6 rounded bg-stone-100 dark:bg-stone-800" />
        </div>
      ))}
    </div>
  );
}

function TopicFilter({
  categories,
  selected,
  onSelect,
}: {
  categories: CategoryCount[];
  selected: string | undefined;
  onSelect: (slug: string | undefined) => void;
}) {
  const visible = categories.filter((c) => c.count > 0);
  const chip = (active: boolean) =>
    `shrink-0 rounded-full border px-3 py-1 text-sm transition ${
      active
        ? "border-indigo-600 bg-indigo-600 text-white"
        : "border-stone-200 bg-white text-stone-700 hover:bg-stone-100 dark:border-stone-800 dark:bg-stone-900 dark:text-stone-300 dark:hover:bg-stone-800"
    }`;
  return (
    <>
      {/* Mobile: one scrollable row of chips. */}
      <div className="-mx-4 mb-4 flex gap-2 overflow-x-auto px-4 pb-1 md:hidden">
        <button onClick={() => onSelect(undefined)} className={chip(!selected)}>
          Todos los temas
        </button>
        {visible.map((c) => (
          <button key={c.slug} onClick={() => onSelect(c.slug)} className={chip(selected === c.slug)}>
            {c.name} <span className="opacity-60">{c.count}</span>
          </button>
        ))}
      </div>
      {/* Desktop: sticky list. */}
      <nav aria-label="Temas" className="hidden md:block">
        <h2 className="mb-2 px-3 text-xs font-semibold uppercase tracking-wider text-stone-500">Temas</h2>
        <ul className="space-y-0.5 text-sm">
          <li>
            <button
              onClick={() => onSelect(undefined)}
              className={`w-full rounded-lg px-3 py-1.5 text-left transition ${
                !selected
                  ? "bg-indigo-50 font-medium text-indigo-800 dark:bg-indigo-950 dark:text-indigo-200"
                  : "text-stone-700 hover:bg-stone-100 dark:text-stone-300 dark:hover:bg-stone-800"
              }`}
            >
              Todos
            </button>
          </li>
          {visible.map((c) => (
            <li key={c.slug}>
              <button
                onClick={() => onSelect(c.slug)}
                className={`flex w-full items-center justify-between gap-2 rounded-lg px-3 py-1.5 text-left transition ${
                  selected === c.slug
                    ? "bg-indigo-50 font-medium text-indigo-800 dark:bg-indigo-950 dark:text-indigo-200"
                    : "text-stone-700 hover:bg-stone-100 dark:text-stone-300 dark:hover:bg-stone-800"
                }`}
              >
                <span>{c.name}</span>
                <span className="text-xs tabular-nums text-stone-500">{c.count}</span>
              </button>
            </li>
          ))}
        </ul>
      </nav>
    </>
  );
}

export default function Dashboard() {
  const [view, setView] = useState<View>("feed");
  const [contentType, setContentType] = useState<ContentType | undefined>();
  const [category, setCategory] = useState<string | undefined>();
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<"recent" | "relevance">("recent");
  const [library, setLibrary] = useState<"any" | LibraryStatus | undefined>();
  const [offset, setOffset] = useState(0);

  const [stats, setStats] = useState<Stats | null>(null);
  const [categories, setCategories] = useState<CategoryCount[]>([]);
  const [page, setPage] = useState<DocumentPage | null>(null);
  const [digest, setDigest] = useState<Digest | null | undefined>(undefined);
  const [digestKind, setDigestKind] = useState<"daily" | "weekly">("daily");
  const [error, setError] = useState<string | null>(null);
  const [jobStatus, setJobStatus] = useState<JobStatus | null>(null);

  // Debounce the search box so we do not query on every keystroke.
  useEffect(() => {
    const timer = setTimeout(() => {
      setQuery(search);
      setOffset(0);
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    fetchJobStatus().then(setJobStatus).catch(() => undefined);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([fetchStats(controller.signal), fetchCategories(controller.signal)])
      .then(([s, c]) => {
        setStats(s);
        setCategories(c);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(errorMessage(e));
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    fetchDocuments(
      { contentType, category, q: query, library, sort, limit: PAGE_SIZE, offset },
      controller.signal,
    )
      .then((result) => {
        setPage(result);
        setError(null);
      })
      .catch((e) => {
        if (!controller.signal.aborted) setError(errorMessage(e));
      });
    return () => controller.abort();
  }, [contentType, category, query, library, sort, offset]);

  useEffect(() => {
    if (view !== "digest" || digest !== undefined) return;
    const controller = new AbortController();
    fetchLatestDigest(controller.signal, digestKind)
      .then(setDigest)
      .catch((e) => {
        if (!controller.signal.aborted) setError(errorMessage(e));
      });
    return () => controller.abort();
  }, [view, digest, digestKind]);

  const total = page?.total ?? 0;
  const byType = stats?.documents_by_type ?? {};
  const allCount = Object.values(byType).reduce((a, b) => a + b, 0);
  const lastSuccess = stats?.sources
    .map((s) => s.last_success_at)
    .filter((v): v is string => Boolean(v))
    .sort()
    .at(-1);
  const categoryName = categories.find((c) => c.slug === category)?.name;
  const filtering = Boolean(contentType || category || query.trim() || library);

  function pick<T>(setter: (value: T) => void) {
    return (value: T) => {
      setter(value);
      setOffset(0);
    };
  }

  function clearFilters() {
    setContentType(undefined);
    setCategory(undefined);
    setSearch("");
    setQuery("");
    setLibrary(undefined);
    setOffset(0);
  }

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-20 border-b border-stone-200 bg-stone-50/85 backdrop-blur dark:border-stone-800 dark:bg-stone-950/85">
        <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <div className="flex items-center gap-2.5">
            <span className="grid h-9 w-9 place-items-center rounded-xl bg-indigo-600 text-white">
              <Icon name="radar" className="h-5 w-5" />
            </span>
            <div className="leading-tight">
              <h1 className="text-lg font-bold tracking-tight">AI &amp; Data Radar</h1>
              <p className="text-xs text-stone-500">
                {lastSuccess ? `Actualizado ${relativeTime(lastSuccess)}` : "Sin datos todavía"}
              </p>
            </div>
          </div>
          <nav
            aria-label="Secciones"
            className="order-last flex w-full gap-1 overflow-x-auto sm:order-none sm:ml-auto sm:w-auto"
          >
            {VIEWS.map((v) => (
              <button
                key={v.id}
                onClick={() => setView(v.id)}
                aria-current={view === v.id ? "page" : undefined}
                className={`shrink-0 rounded-lg px-3.5 py-1.5 text-sm font-medium transition ${
                  view === v.id
                    ? "bg-stone-900 text-white dark:bg-stone-100 dark:text-stone-900"
                    : "text-stone-600 hover:bg-stone-200 dark:text-stone-400 dark:hover:bg-stone-800"
                }`}
              >
                {v.label}
              </button>
            ))}
          </nav>
          <div className="ml-auto sm:ml-0">
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6">
        {jobStatus && (jobStatus.stale || jobStatus.failed.length > 0) && (
          <div
            role="status"
            className="mb-4 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-100"
          >
            {jobStatus.failed.length > 0
              ? `La última actualización diaria falló en: ${jobStatus.failed.join(", ")}.`
              : jobStatus.last_run_at
                ? `La actualización diaria no se ejecuta desde ${relativeTime(jobStatus.last_run_at)}. Los datos pueden estar desfasados.`
                : "Todavía no consta ninguna actualización diaria."}
          </div>
        )}

        {error && (
          <div className="mb-4">
            <ErrorBanner>
              No se pudo cargar: {error}. ¿Está arrancado el backend (<code>scripts/run_radar.sh</code>)?
            </ErrorBanner>
          </div>
        )}

        {view === "ask" ? (
          <AskPanel />
        ) : view === "alerts" ? (
          <AlertsPanel
            onTopic={(slug) => {
              clearFilters();
              setCategory(slug);
              setView("feed");
            }}
          />
        ) : view === "trends" ? (
          <TrendsPanel
            onSearch={(term) => {
              clearFilters();
              setSearch(term);
              setView("feed");
            }}
          />
        ) : view === "digest" ? (
          <section className="mx-auto max-w-3xl">
            <div role="group" aria-label="Tipo de digest" className="mb-4 flex w-fit overflow-hidden rounded-lg border border-stone-200 bg-white text-sm dark:border-stone-800 dark:bg-stone-900">
              {(["daily", "weekly"] as const).map((kind) => (
                <button
                  key={kind}
                  aria-pressed={digestKind === kind}
                  onClick={() => {
                    setDigest(undefined);
                    setDigestKind(kind);
                  }}
                  className={`px-3.5 py-2 transition ${
                    digestKind === kind
                      ? "bg-stone-900 font-medium text-white dark:bg-stone-100 dark:text-stone-900"
                      : "text-stone-600 hover:bg-stone-100 dark:text-stone-400 dark:hover:bg-stone-800"
                  }`}
                >
                  {kind === "daily" ? "Diario" : "Semanal"}
                </button>
              ))}
            </div>
            <div className="rounded-2xl border border-stone-200 bg-white p-6 shadow-sm dark:border-stone-800 dark:bg-stone-900 sm:p-8">
            {digest === undefined ? (
              <Skeleton />
            ) : digest === null ? (
              <p className="text-stone-500">
                {digestKind === "weekly"
                  ? "Todavía no hay resumen semanal: se genera cada domingo con el job diario."
                  : "Todavía no se ha generado ningún digest."}
              </p>
            ) : (
              <div className="prose-radar">
                <ReactMarkdown
                  components={{
                    a: ({ href, children }) => (
                      <a href={href} target="_blank" rel="noopener noreferrer">
                        {children}
                      </a>
                    ),
                  }}
                >
                  {digest.markdown}
                </ReactMarkdown>
              </div>
            )}
            </div>
          </section>
        ) : (
          <div className="grid grid-cols-[minmax(0,1fr)] gap-x-8 md:grid-cols-[220px_minmax(0,1fr)]">
            <aside className="md:sticky md:top-24 md:self-start">
              <TopicFilter categories={categories} selected={category} onSelect={pick(setCategory)} />
            </aside>

            <section>
              <div className="mb-5 space-y-3">
                <div className="relative">
                  <span className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-stone-400">
                    <Icon name="search" className="h-5 w-5" />
                  </span>
                  <input
                    type="search"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Buscar por palabras en títulos y textos…"
                    aria-label="Buscar"
                    className="w-full rounded-xl border border-stone-200 bg-white py-3 pl-11 pr-4 text-base shadow-sm placeholder:text-stone-400 dark:border-stone-800 dark:bg-stone-900"
                  />
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <div
                    role="group"
                    aria-label="Tipo de contenido"
                    className="flex max-w-full overflow-x-auto rounded-lg border border-stone-200 bg-white text-sm dark:border-stone-800 dark:bg-stone-900"
                  >
                    {[undefined, ...(Object.keys(TYPE_LABELS) as ContentType[])].map((t) => (
                      <button
                        key={t ?? "all"}
                        onClick={() => pick(setContentType)(t)}
                        aria-pressed={contentType === t}
                        className={`shrink-0 px-3 py-2 transition ${
                          contentType === t
                            ? "bg-stone-900 font-medium text-white dark:bg-stone-100 dark:text-stone-900"
                            : "text-stone-600 hover:bg-stone-100 dark:text-stone-400 dark:hover:bg-stone-800"
                        }`}
                      >
                        {t ? TYPE_LABELS[t] : "Todo"}
                        <span className="ml-1.5 text-xs opacity-60">{t ? (byType[t] ?? "") : allCount || ""}</span>
                      </button>
                    ))}
                  </div>
                  <select
                    aria-label="Ordenar"
                    value={sort}
                    onChange={(e) => pick(setSort)(e.target.value as typeof sort)}
                    className={`${selectClass} sm:ml-auto`}
                  >
                    <option value="recent">Más recientes</option>
                    <option value="relevance">Más relevantes</option>
                  </select>
                  <select
                    aria-label="Filtrar por biblioteca"
                    value={library ?? ""}
                    onChange={(e) =>
                      pick(setLibrary)((e.target.value || undefined) as typeof library)
                    }
                    className={selectClass}
                  >
                    <option value="">Toda la colección</option>
                    <option value="any">Mi biblioteca</option>
                    {(Object.keys(LIBRARY_LABELS) as LibraryStatus[]).map((s) => (
                      <option key={s} value={s}>
                        {LIBRARY_LABELS[s]}
                      </option>
                    ))}
                  </select>
                </div>
                <p className="text-sm text-stone-500" aria-live="polite">
                  {page === null
                    ? "Cargando…"
                    : `${total} ${total === 1 ? "documento" : "documentos"}${categoryName ? ` en ${categoryName}` : ""}${
                        query.trim()
                          ? ` · coinciden con «${query.trim()}»`
                          : sort === "relevance"
                            ? " · por relevancia"
                            : " · más recientes primero"
                      }`}
                </p>
              </div>

              {page === null ? (
                <Skeleton />
              ) : page.items.length === 0 ? (
                <div className="rounded-2xl border border-dashed border-stone-300 p-10 text-center dark:border-stone-700">
                  <p className="font-medium">No hay resultados con estos filtros.</p>
                  <p className="mt-1 text-sm text-stone-500">
                    Prueba con otras palabras o quita algún filtro.
                  </p>
                  {filtering && (
                    <button onClick={clearFilters} className={`${buttonGhost} mt-4`}>
                      Quitar filtros
                    </button>
                  )}
                </div>
              ) : (
                <div className="space-y-4">
                  {page.items.map((doc) => (
                    <DocumentCard
                      key={doc.id}
                      doc={doc}
                      onTopic={pick(setCategory)}
                      onUpdated={(updated) =>
                        setPage((current) =>
                          current
                            ? {
                                ...current,
                                items: current.items.map((d) => (d.id === updated.id ? updated : d)),
                              }
                            : current,
                        )
                      }
                    />
                  ))}
                </div>
              )}

              {total > PAGE_SIZE && (
                <nav
                  aria-label="Paginación"
                  className="mt-6 flex items-center justify-between text-sm"
                >
                  <button
                    disabled={offset === 0}
                    onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                    className={`${buttonGhost} disabled:opacity-40`}
                  >
                    ← Anterior
                  </button>
                  <span className="text-stone-500">
                    {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} de {total}
                  </span>
                  <button
                    disabled={offset + PAGE_SIZE >= total}
                    onClick={() => setOffset(offset + PAGE_SIZE)}
                    className={`${buttonGhost} disabled:opacity-40`}
                  >
                    Siguiente →
                  </button>
                </nav>
              )}
            </section>
          </div>
        )}
      </main>

      <footer className="border-t border-stone-200 py-4 text-center text-xs text-stone-500 dark:border-stone-800">
        Todo se procesa en tu equipo. Los resúmenes y respuestas son interpretaciones de un modelo local, no datos de la fuente.
      </footer>
    </div>
  );
}
