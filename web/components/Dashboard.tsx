"use client";

import { useEffect, useState } from "react";

import { AskPanel } from "@/components/AskPanel";
import ReactMarkdown from "react-markdown";
import {
  LIBRARY_LABELS,
  RELEVANCE_LABELS,
  addNote,
  deleteNote,
  fetchCategories,
  fetchDocuments,
  fetchLatestDigest,
  fetchStats,
  removeFromLibrary,
  setLibraryStatus,
  summarizeDocument,
  type CategoryCount,
  type ContentType,
  type Digest,
  type LibraryStatus,
  type DocumentPage,
  type RadarDocument,
  type Stats,
} from "@/lib/api";

const PAGE_SIZE = 20;

const TYPE_LABELS: Record<ContentType, string> = {
  research: "Investigación",
  release: "Releases",
  model: "Modelos",
};

const TYPE_BADGE: Record<ContentType, string> = {
  research: "bg-violet-100 text-violet-800 dark:bg-violet-950 dark:text-violet-200",
  release: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200",
  model: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-200",
};

type View = "feed" | "digest" | "ask";

function formatDate(value: string | null): string {
  if (!value) return "fecha desconocida";
  return new Date(value).toLocaleDateString("es-ES", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "error desconocido";
}

function DocumentCard({
  doc,
  onUpdated,
}: {
  doc: RadarDocument;
  onUpdated: (doc: RadarDocument) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [summaryError, setSummaryError] = useState<string | null>(null);

  const [notesOpen, setNotesOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const [personalError, setPersonalError] = useState<string | null>(null);

  async function personal(action: () => Promise<RadarDocument | void>) {
    setPersonalError(null);
    try {
      const updated = await action();
      if (updated) onUpdated(updated);
    } catch (e) {
      setPersonalError(errorMessage(e));
    }
  }

  async function summarize(force: boolean) {
    setBusy(true);
    setSummaryError(null);
    try {
      onUpdated(await summarizeDocument(doc.id, force));
    } catch (e) {
      setSummaryError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className="rounded-lg border border-neutral-200 p-4 dark:border-neutral-800">
      <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
        <span className={`rounded px-2 py-0.5 font-medium ${TYPE_BADGE[doc.content_type]}`}>
          {TYPE_LABELS[doc.content_type]}
        </span>
        <span className="text-neutral-500">{formatDate(doc.published_at)}</span>
        {doc.relevance && (
          <span
            title={
              "Relevancia estimada con reglas locales (no es IA ni una medida de calidad):\n" +
              Object.entries(doc.relevance.components)
                .map(([key, value]) =>
                  `${RELEVANCE_LABELS[key] ?? key}: ${value === null ? "sin dato" : Math.round(value * 100)}`,
                )
                .join("\n")
            }
            className="cursor-help rounded border border-neutral-300 px-1.5 py-0.5 text-neutral-600 dark:border-neutral-700 dark:text-neutral-400"
          >
            Relevancia {doc.relevance.score}
          </span>
        )}
        {doc.content_type === "research" && (
          <span className="text-neutral-500">· preprint sin revisión por pares</span>
        )}
      </div>
      <h3 className="font-semibold leading-snug">
        {doc.url ? (
          <a href={doc.url} target="_blank" rel="noopener noreferrer" className="hover:underline">
            {doc.title}
          </a>
        ) : (
          doc.title
        )}
      </h3>
      {doc.ai_summary ? (
        <p className="mt-2 text-sm">
          <span className="font-medium">Resumen (IA, {doc.ai_summary.model_name}): </span>
          {doc.ai_summary.text}
        </p>
      ) : doc.abstract ? (
        <p className="mt-2 line-clamp-3 text-sm text-neutral-600 dark:text-neutral-400">
          {doc.abstract}
        </p>
      ) : null}
      <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
        {doc.has_text ? (
          <button
            onClick={() => summarize(Boolean(doc.ai_summary))}
            disabled={busy}
            className="rounded border border-neutral-300 px-2.5 py-1 hover:bg-neutral-100 disabled:opacity-60 dark:border-neutral-700 dark:hover:bg-neutral-800"
          >
            {busy
              ? "Resumiendo con IA… (unos segundos)"
              : doc.ai_summary
                ? "Volver a resumir"
                : "Resumir con IA"}
          </button>
        ) : (
          <span className="text-neutral-500">Sin texto que resumir</span>
        )}
        {summaryError && (
          <span role="alert" className="text-red-700 dark:text-red-300">
            {summaryError}
          </span>
        )}
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2 text-xs">
        <select
          aria-label="Biblioteca personal"
          value={doc.library?.status ?? ""}
          onChange={(e) => {
            const value = e.target.value as LibraryStatus | "";
            void personal(() =>
              value === "" ? removeFromLibrary(doc.id) : setLibraryStatus(doc.id, value),
            );
          }}
          className="rounded border border-neutral-300 bg-transparent px-2 py-1 dark:border-neutral-700"
        >
          <option value="">Guardar en mi biblioteca…</option>
          {(Object.keys(LIBRARY_LABELS) as LibraryStatus[]).map((status) => (
            <option key={status} value={status}>
              {LIBRARY_LABELS[status]}
            </option>
          ))}
        </select>
        <button
          onClick={() => setNotesOpen((open) => !open)}
          className="rounded border border-neutral-300 px-2.5 py-1 hover:bg-neutral-100 dark:border-neutral-700 dark:hover:bg-neutral-800"
        >
          Notas{doc.notes.length > 0 ? ` (${doc.notes.length})` : ""}
        </button>
        {personalError && (
          <span role="alert" className="text-red-700 dark:text-red-300">
            {personalError}
          </span>
        )}
      </div>
      {notesOpen && (
        <div className="mt-2 space-y-2 rounded-md bg-neutral-50 p-3 text-sm dark:bg-neutral-900">
          {doc.notes.map((note) => (
            <div key={note.id} className="flex items-start justify-between gap-2">
              <p className="whitespace-pre-wrap">
                {note.content}{" "}
                <span className="text-xs text-neutral-500">{formatDate(note.created_at)}</span>
              </p>
              <button
                aria-label="Borrar nota"
                onClick={() =>
                  void personal(async () => {
                    await deleteNote(note.id);
                    return { ...doc, notes: doc.notes.filter((n) => n.id !== note.id) };
                  })
                }
                className="text-neutral-500 hover:text-red-700"
              >
                ✕
              </button>
            </div>
          ))}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const content = draft.trim();
              if (!content) return;
              void personal(async () => {
                const updated = await addNote(doc.id, content);
                setDraft("");
                return updated;
              });
            }}
            className="flex gap-2"
          >
            <textarea
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              placeholder="Escribe una nota…"
              rows={2}
              maxLength={5000}
              className="flex-1 rounded border border-neutral-300 bg-transparent px-2 py-1 dark:border-neutral-700"
            />
            <button
              type="submit"
              disabled={!draft.trim()}
              className="self-end rounded bg-neutral-900 px-3 py-1 text-white disabled:opacity-50 dark:bg-neutral-100 dark:text-neutral-900"
            >
              Añadir
            </button>
          </form>
        </div>
      )}
      {doc.categories.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {doc.categories.map((c) => (
            <span
              key={c.slug}
              className="rounded-full bg-neutral-100 px-2 py-0.5 text-xs text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300"
            >
              {c.name}
            </span>
          ))}
        </div>
      )}
    </article>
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
  const [error, setError] = useState<string | null>(null);

  // Debounce the search box so we do not query on every keystroke.
  useEffect(() => {
    const timer = setTimeout(() => {
      setQuery(search);
      setOffset(0);
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);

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
    fetchLatestDigest(controller.signal)
      .then(setDigest)
      .catch((e) => {
        if (!controller.signal.aborted) setError(errorMessage(e));
      });
    return () => controller.abort();
  }, [view, digest]);

  const total = page?.total ?? 0;
  const byType = stats?.documents_by_type ?? {};
  const lastSuccess = stats?.sources
    .map((s) => s.last_success_at)
    .filter((v): v is string => Boolean(v))
    .sort()
    .at(-1);

  function selectType(next: ContentType | undefined) {
    setContentType(next);
    setOffset(0);
  }

  return (
    <div className="mx-auto w-full max-w-6xl px-4 py-6">
      <header className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">AI &amp; Data Radar</h1>
          <p className="text-sm text-neutral-500">
            {lastSuccess
              ? `Última actualización: ${new Date(lastSuccess).toLocaleString("es-ES")}`
              : "Sin datos todavía"}
          </p>
        </div>
        <nav className="flex gap-1 rounded-lg bg-neutral-100 p-1 text-sm dark:bg-neutral-900">
          {(["feed", "ask", "digest"] as const).map((v) => (
            <button
              key={v}
              onClick={() => setView(v)}
              className={`rounded-md px-3 py-1.5 ${
                view === v ? "bg-white font-medium shadow-sm dark:bg-neutral-800" : "text-neutral-500"
              }`}
            >
              {v === "feed" ? "Radar" : v === "ask" ? "Preguntar" : "Digest de hoy"}
            </button>
          ))}
        </nav>
      </header>

      {error && (
        <div role="alert" className="mb-4 rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-800 dark:border-red-900 dark:bg-red-950 dark:text-red-200">
          No se pudo cargar: {error}. ¿Está arrancado el backend (
          <code>uvicorn backend.app.main:app</code>)?
        </div>
      )}

      {view === "ask" ? (
        <AskPanel />
      ) : view === "digest" ? (
        <section className="rounded-lg border border-neutral-200 p-5 dark:border-neutral-800">
          {digest === undefined ? (
            <p className="text-neutral-500">Cargando…</p>
          ) : digest === null ? (
            <p className="text-neutral-500">Todavía no se ha generado ningún digest.</p>
          ) : (
            <div className="max-w-none space-y-3 [&_a]:underline [&_h1]:text-xl [&_h1]:font-bold [&_h2]:mt-6 [&_h2]:text-lg [&_h2]:font-semibold [&_h3]:mt-4 [&_h3]:font-semibold">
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
        </section>
      ) : (
        <div className="grid gap-6 md:grid-cols-[220px_1fr]">
          <aside className="space-y-4">
            <div>
              <h2 className="mb-2 text-xs font-semibold uppercase tracking-wide text-neutral-500">
                Temas
              </h2>
              <ul className="space-y-0.5 text-sm">
                <li>
                  <button
                    onClick={() => {
                      setCategory(undefined);
                      setOffset(0);
                    }}
                    className={`w-full rounded px-2 py-1 text-left ${!category ? "bg-neutral-100 font-medium dark:bg-neutral-800" : ""}`}
                  >
                    Todos
                  </button>
                </li>
                {categories
                  .filter((c) => c.count > 0)
                  .map((c) => (
                    <li key={c.slug}>
                      <button
                        onClick={() => {
                          setCategory(c.slug);
                          setOffset(0);
                        }}
                        className={`flex w-full justify-between rounded px-2 py-1 text-left ${category === c.slug ? "bg-neutral-100 font-medium dark:bg-neutral-800" : ""}`}
                      >
                        <span>{c.name}</span>
                        <span className="text-neutral-500">{c.count}</span>
                      </button>
                    </li>
                  ))}
              </ul>
            </div>
          </aside>

          <section>
            <div className="mb-4 flex flex-wrap items-center gap-2">
              <div className="flex gap-1 text-sm">
                <button
                  onClick={() => selectType(undefined)}
                  className={`rounded-full border px-3 py-1 ${!contentType ? "border-neutral-900 bg-neutral-900 text-white dark:border-white dark:bg-white dark:text-black" : "border-neutral-300 dark:border-neutral-700"}`}
                >
                  Todo
                </button>
                {(Object.keys(TYPE_LABELS) as ContentType[]).map((t) => (
                  <button
                    key={t}
                    onClick={() => selectType(t)}
                    className={`rounded-full border px-3 py-1 ${contentType === t ? "border-neutral-900 bg-neutral-900 text-white dark:border-white dark:bg-white dark:text-black" : "border-neutral-300 dark:border-neutral-700"}`}
                  >
                    {TYPE_LABELS[t]}
                    {byType[t] !== undefined && (
                      <span className="ml-1 opacity-60">{byType[t]}</span>
                    )}
                  </button>
                ))}
              </div>
              <select
                aria-label="Ordenar"
                value={sort}
                onChange={(e) => {
                  setSort(e.target.value as typeof sort);
                  setOffset(0);
                }}
                className="rounded-md border border-neutral-300 bg-transparent px-2 py-1.5 text-sm dark:border-neutral-700"
              >
                <option value="recent">Más recientes</option>
                <option value="relevance">Más relevantes</option>
              </select>
              <select
                aria-label="Filtrar por biblioteca"
                value={library ?? ""}
                onChange={(e) => {
                  setLibrary((e.target.value || undefined) as typeof library);
                  setOffset(0);
                }}
                className="rounded-md border border-neutral-300 bg-transparent px-2 py-1.5 text-sm dark:border-neutral-700"
              >
                <option value="">Toda la colección</option>
                <option value="any">Mi biblioteca (todo)</option>
                {(Object.keys(LIBRARY_LABELS) as LibraryStatus[]).map((status) => (
                  <option key={status} value={status}>
                    {LIBRARY_LABELS[status]}
                  </option>
                ))}
              </select>
              <input
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Buscar en títulos y resúmenes…"
                aria-label="Buscar"
                className="min-w-48 flex-1 rounded-md border border-neutral-300 bg-transparent px-3 py-1.5 text-sm dark:border-neutral-700"
              />
            </div>

            {page === null ? (
              <p className="text-neutral-500">Cargando…</p>
            ) : page.items.length === 0 ? (
              <p className="text-neutral-500">No hay resultados con estos filtros.</p>
            ) : (
              <div className="space-y-3">
                {page.items.map((doc) => (
                  <DocumentCard
                    key={doc.id}
                    doc={doc}
                    onUpdated={(updated) =>
                      setPage((current) =>
                        current
                          ? {
                              ...current,
                              items: current.items.map((d) =>
                                d.id === updated.id ? updated : d,
                              ),
                            }
                          : current,
                      )
                    }
                  />
                ))}
              </div>
            )}

            {total > PAGE_SIZE && (
              <div className="mt-4 flex items-center justify-between text-sm">
                <button
                  disabled={offset === 0}
                  onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                  className="rounded border border-neutral-300 px-3 py-1 disabled:opacity-40 dark:border-neutral-700"
                >
                  ← Anterior
                </button>
                <span className="text-neutral-500">
                  {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} de {total}
                </span>
                <button
                  disabled={offset + PAGE_SIZE >= total}
                  onClick={() => setOffset(offset + PAGE_SIZE)}
                  className="rounded border border-neutral-300 px-3 py-1 disabled:opacity-40 dark:border-neutral-700"
                >
                  Siguiente →
                </button>
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}
