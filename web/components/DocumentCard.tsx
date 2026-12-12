"use client";

import { useState } from "react";

import { Icon, buttonGhost, errorMessage, formatDate } from "@/components/ui";
import {
  LIBRARY_LABELS,
  RELEVANCE_LABELS,
  addNote,
  deleteNote,
  removeFromLibrary,
  setLibraryStatus,
  summarizeDocument,
  type ContentType,
  type LibraryStatus,
  type RadarDocument,
} from "@/lib/api";

export const TYPE_LABELS: Record<ContentType, string> = {
  research: "Investigación",
  release: "Releases",
  model: "Modelos",
  article: "Artículos",
};

const TYPE_STYLE: Record<ContentType, { label: string; badge: string }> = {
  research: {
    label: "Investigación",
    badge: "bg-violet-100 text-violet-800 dark:bg-violet-950 dark:text-violet-200",
  },
  release: {
    label: "Release",
    badge: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200",
  },
  model: {
    label: "Modelo",
    badge: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-200",
  },
  article: {
    label: "Artículo",
    badge: "bg-sky-100 text-sky-800 dark:bg-sky-950 dark:text-sky-200",
  },
};

const STATUS_STYLE: Record<LibraryStatus, string> = {
  to_review: "border-sky-300 bg-sky-50 text-sky-800 dark:border-sky-800 dark:bg-sky-950 dark:text-sky-200",
  reading: "border-indigo-300 bg-indigo-50 text-indigo-800 dark:border-indigo-800 dark:bg-indigo-950 dark:text-indigo-200",
  understood: "border-emerald-300 bg-emerald-50 text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950 dark:text-emerald-200",
  implemented: "border-teal-300 bg-teal-50 text-teal-800 dark:border-teal-800 dark:bg-teal-950 dark:text-teal-200",
  discarded: "border-stone-300 bg-stone-100 text-stone-500 dark:border-stone-700 dark:bg-stone-800 dark:text-stone-400",
};

function relevanceHint(doc: RadarDocument): string {
  if (!doc.relevance) return "";
  const rows = Object.entries(doc.relevance.components).map(
    ([key, value]) =>
      `${RELEVANCE_LABELS[key] ?? key}: ${value === null ? "sin dato" : Math.round(value * 100)}`,
  );
  return `Relevancia estimada con reglas locales (no es IA ni una medida de calidad)\n${rows.join("\n")}`;
}

export function DocumentCard({
  doc,
  onUpdated,
  onTopic,
}: {
  doc: RadarDocument;
  onUpdated: (doc: RadarDocument) => void;
  onTopic?: (slug: string) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [notesOpen, setNotesOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState<string | null>(null);

  const style = TYPE_STYLE[doc.content_type];
  const status = doc.library?.status;

  async function run(action: () => Promise<RadarDocument | void>) {
    setError(null);
    try {
      const updated = await action();
      if (updated) onUpdated(updated);
    } catch (e) {
      setError(errorMessage(e));
    }
  }

  async function summarize() {
    setBusy(true);
    await run(() => summarizeDocument(doc.id, Boolean(doc.ai_summary)));
    setBusy(false);
  }

  const longAbstract = (doc.abstract?.length ?? 0) > 320;

  return (
    <article className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm transition hover:shadow-md dark:border-stone-800 dark:bg-stone-900 sm:p-6">
      <header className="mb-3 flex flex-wrap items-center gap-x-3 gap-y-1.5 text-sm">
        <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${style.badge}`}>
          {style.label}
        </span>
        <time className="text-stone-500 dark:text-stone-400">{formatDate(doc.published_at)}</time>
        {doc.content_type === "research" && (
          <span
            className="text-xs text-stone-500 dark:text-stone-400"
            title="Los preprints de arXiv no han pasado revisión por pares"
          >
            Preprint · sin revisión por pares
          </span>
        )}
        {doc.relevance && (
          <span
            title={relevanceHint(doc)}
            className="ml-auto flex cursor-help items-center gap-2 text-xs text-stone-500 dark:text-stone-400"
          >
            <span className="hidden sm:inline">Relevancia</span>
            <span className="h-1.5 w-16 overflow-hidden rounded-full bg-stone-200 dark:bg-stone-700">
              <span
                className="block h-full rounded-full bg-indigo-500"
                style={{ width: `${doc.relevance.score}%` }}
              />
            </span>
            <span className="w-6 tabular-nums font-medium">{doc.relevance.score}</span>
          </span>
        )}
      </header>

      <h3 className="text-lg font-semibold leading-snug tracking-tight">
        {doc.url ? (
          <a
            href={doc.url}
            target="_blank"
            rel="noopener noreferrer"
            className="hover:text-indigo-600 hover:underline dark:hover:text-indigo-300"
          >
            {doc.title}
          </a>
        ) : (
          doc.title
        )}
      </h3>

      {doc.ai_summary && (
        <div className="mt-3 max-w-prose rounded-xl border-l-4 border-indigo-400 bg-indigo-50 px-4 py-3 dark:border-indigo-500 dark:bg-indigo-950/40">
          <p className="mb-1 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-indigo-700 dark:text-indigo-300">
            <Icon name="sparkles" className="h-3.5 w-3.5" />
            Resumen con IA · {doc.ai_summary.model_name}
          </p>
          <p className="leading-relaxed">{doc.ai_summary.text}</p>
        </div>
      )}

      {doc.abstract && (
        <div className="mt-3 max-w-prose">
          <p
            className={`leading-relaxed text-stone-600 dark:text-stone-400 ${
              expanded ? "" : doc.ai_summary ? "hidden" : "line-clamp-3"
            }`}
          >
            {doc.abstract}
          </p>
          {(longAbstract || doc.ai_summary) && (
            <button
              onClick={() => setExpanded((v) => !v)}
              className="mt-1 text-sm font-medium text-indigo-600 hover:underline dark:text-indigo-300"
            >
              {expanded ? "Ocultar texto original" : doc.ai_summary ? "Ver texto original" : "Leer más"}
            </button>
          )}
        </div>
      )}

      <div className="mt-4 flex flex-wrap items-center gap-2">
        {doc.has_text ? (
          <button onClick={summarize} disabled={busy} className={buttonGhost}>
            <Icon name="sparkles" />
            {busy ? "Resumiendo… unos segundos" : doc.ai_summary ? "Volver a resumir" : "Resumir con IA"}
          </button>
        ) : (
          <span className="text-sm text-stone-500">Sin texto que resumir</span>
        )}

        <label
          className={`relative inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-sm transition ${
            status
              ? STATUS_STYLE[status]
              : "border-stone-200 bg-white text-stone-700 hover:bg-stone-100 dark:border-stone-800 dark:bg-stone-900 dark:text-stone-300 dark:hover:bg-stone-800"
          }`}
        >
          <Icon name="bookmark" />
          <select
            aria-label="Biblioteca personal"
            value={status ?? ""}
            onChange={(e) => {
              const value = e.target.value as LibraryStatus | "";
              void run(() =>
                value === "" ? removeFromLibrary(doc.id) : setLibraryStatus(doc.id, value),
              );
            }}
            className="cursor-pointer appearance-none bg-transparent pr-1 outline-none"
          >
            <option value="">Guardar</option>
            {(Object.keys(LIBRARY_LABELS) as LibraryStatus[]).map((s) => (
              <option key={s} value={s}>
                {LIBRARY_LABELS[s]}
              </option>
            ))}
          </select>
          <Icon name="chevron" className="h-3.5 w-3.5 opacity-60" />
        </label>

        {!status && (
          <button
            onClick={() => void run(() => setLibraryStatus(doc.id, "to_review"))}
            className={buttonGhost}
            title="Guarda el documento y hace que temas parecidos suban en la relevancia"
          >
            👍 Me interesa
          </button>
        )}
        {status !== "discarded" && (
          <button
            onClick={() => void run(() => setLibraryStatus(doc.id, "discarded"))}
            className={buttonGhost}
            title="Lo descarta y hace que temas parecidos bajen en la relevancia"
          >
            👎 No me interesa
          </button>
        )}

        <button
          onClick={() => setNotesOpen((v) => !v)}
          aria-expanded={notesOpen}
          className={buttonGhost}
        >
          <Icon name="note" />
          Notas{doc.notes.length > 0 ? ` (${doc.notes.length})` : ""}
        </button>

        {error && (
          <span role="alert" className="text-sm text-red-700 dark:text-red-300">
            {error}
          </span>
        )}
      </div>

      {notesOpen && (
        <div className="mt-3 space-y-3 rounded-xl bg-stone-50 p-4 dark:bg-stone-950/60">
          {doc.notes.length === 0 && (
            <p className="text-sm text-stone-500">Aún no hay notas. Escribe lo que quieras recordar.</p>
          )}
          {doc.notes.map((note) => (
            <div key={note.id} className="flex items-start justify-between gap-3">
              <p className="whitespace-pre-wrap leading-relaxed">
                {note.content}
                <span className="ml-2 text-xs text-stone-500">{formatDate(note.created_at)}</span>
              </p>
              <button
                aria-label="Borrar nota"
                onClick={() =>
                  void run(async () => {
                    await deleteNote(note.id);
                    return { ...doc, notes: doc.notes.filter((n) => n.id !== note.id) };
                  })
                }
                className="rounded p-1 text-stone-400 hover:bg-stone-200 hover:text-red-600 dark:hover:bg-stone-800"
              >
                <Icon name="x" />
              </button>
            </div>
          ))}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const content = draft.trim();
              if (!content) return;
              void run(async () => {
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
              className="flex-1 rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm dark:border-stone-700 dark:bg-stone-900"
            />
            <button
              type="submit"
              disabled={!draft.trim()}
              className="self-end rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
            >
              Añadir
            </button>
          </form>
        </div>
      )}

      {doc.categories.length > 0 && (
        <ul className="mt-4 flex flex-wrap gap-1.5">
          {doc.categories.map((c) => (
            <li key={c.slug}>
              <button
                onClick={() => onTopic?.(c.slug)}
                title={`Ver solo «${c.name}»`}
                className="rounded-full bg-stone-100 px-2.5 py-0.5 text-xs text-stone-600 transition hover:bg-indigo-100 hover:text-indigo-800 dark:bg-stone-800 dark:text-stone-300 dark:hover:bg-indigo-950 dark:hover:text-indigo-200"
              >
                {c.name}
              </button>
            </li>
          ))}
        </ul>
      )}
    </article>
  );
}
