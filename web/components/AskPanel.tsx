"use client";

import { Fragment, useState } from "react";

import { ErrorBanner, Icon, buttonPrimary, errorMessage, formatDate } from "@/components/ui";
import { askQuestion, type Answer } from "@/lib/api";

const EXAMPLES = [
  "¿Qué hay de nuevo en modelos para generar vídeo?",
  "¿Qué cambió en las últimas versiones de scikit-learn?",
  "¿Qué trabajos hay sobre detección de anomalías en series temporales?",
];

/** Turn "[1]" markers into small badges that jump to the numbered source. */
function AnswerText({ text }: { text: string }) {
  return (
    <p className="text-[17px] leading-relaxed">
      {text.split(/(\[\d+\])/g).map((part, index) => {
        const match = /^\[(\d+)\]$/.exec(part);
        if (!match) return <Fragment key={index}>{part}</Fragment>;
        return (
          <a
            key={index}
            href={`#fuente-${match[1]}`}
            className="mx-0.5 inline-block rounded bg-indigo-100 px-1.5 text-sm font-medium text-indigo-800 no-underline hover:bg-indigo-200 dark:bg-indigo-950 dark:text-indigo-200"
          >
            {match[1]}
          </a>
        );
      })}
    </p>
  );
}

export function AskPanel() {
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<Answer | null>(null);

  async function ask(text: string) {
    const trimmed = text.trim();
    if (trimmed.length < 3 || busy) return;
    setBusy(true);
    setError(null);
    try {
      setResult(await askQuestion(trimmed));
    } catch (e) {
      setResult(null);
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="mx-auto max-w-3xl space-y-6">
      <div>
        <h2 className="text-2xl font-bold tracking-tight">Pregunta a tu radar</h2>
        <p className="mt-1 text-stone-600 dark:text-stone-400">
          Responde usando solo los documentos que has recopilado y te dice de cuáles sale cada dato.
        </p>
      </div>

      <form
        onSubmit={(event) => {
          event.preventDefault();
          void ask(question);
        }}
        className="flex gap-2"
      >
        <input
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder="Escribe tu pregunta…"
          aria-label="Pregunta"
          maxLength={500}
          className="flex-1 rounded-xl border border-stone-200 bg-white px-4 py-3 text-base shadow-sm placeholder:text-stone-400 dark:border-stone-800 dark:bg-stone-900"
        />
        <button type="submit" disabled={busy || question.trim().length < 3} className={buttonPrimary}>
          <Icon name="send" />
          {busy ? "Pensando…" : "Preguntar"}
        </button>
      </form>

      {busy && (
        <p className="text-sm text-stone-500" aria-live="polite">
          Buscando en tus documentos y redactando la respuesta. La primera pregunta tarda unos segundos mientras arranca el modelo local.
        </p>
      )}

      {!result && !busy && !error && (
        <div>
          <p className="mb-2 text-sm font-medium text-stone-500">Prueba con:</p>
          <ul className="flex flex-col gap-2">
            {EXAMPLES.map((example) => (
              <li key={example}>
                <button
                  onClick={() => {
                    setQuestion(example);
                    void ask(example);
                  }}
                  className="w-full rounded-xl border border-stone-200 bg-white px-4 py-3 text-left text-sm transition hover:border-indigo-300 hover:bg-indigo-50 dark:border-stone-800 dark:bg-stone-900 dark:hover:border-indigo-700 dark:hover:bg-indigo-950/40"
                >
                  {example}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {error && <ErrorBanner>{error}</ErrorBanner>}

      {result && (
        <div className="space-y-6">
          <div className="rounded-2xl border border-stone-200 bg-white p-6 shadow-sm dark:border-stone-800 dark:bg-stone-900">
            <p className="mb-3 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-indigo-700 dark:text-indigo-300">
              <Icon name="sparkles" className="h-3.5 w-3.5" />
              Respuesta con IA{result.model_name ? ` · ${result.model_name}` : ""}
            </p>
            <AnswerText text={result.answer} />
            <p className="mt-4 text-xs text-stone-500">
              Interpretación de las fuentes de abajo. Comprueba los datos importantes en el original.
            </p>
          </div>

          {result.sources.length > 0 && (
            <div>
              <h3 className="mb-3 text-sm font-semibold uppercase tracking-wide text-stone-500">
                Fuentes · la más reciente primero
              </h3>
              <ol className="space-y-2">
                {result.sources.map((doc, index) => {
                  const cited = result.cited.includes(index + 1);
                  return (
                    <li
                      key={doc.id}
                      id={`fuente-${index + 1}`}
                      className={`flex gap-3 rounded-xl border bg-white p-3.5 text-sm dark:bg-stone-900 ${
                        cited
                          ? "border-indigo-300 dark:border-indigo-800"
                          : "border-stone-200 opacity-75 dark:border-stone-800"
                      }`}
                    >
                      <span className="grid h-6 w-6 shrink-0 place-items-center rounded-md bg-stone-100 text-xs font-semibold dark:bg-stone-800">
                        {index + 1}
                      </span>
                      <div>
                        {doc.url ? (
                          <a
                            href={doc.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="font-medium hover:text-indigo-600 hover:underline dark:hover:text-indigo-300"
                          >
                            {doc.title}
                          </a>
                        ) : (
                          <span className="font-medium">{doc.title}</span>
                        )}
                        <p className="text-stone-500">
                          {doc.content_type === "research" ? "Investigación" : doc.content_type === "release" ? "Release" : doc.content_type === "article" ? "Artículo" : "Modelo"} ·{" "}
                          {formatDate(doc.published_at ?? doc.discovered_at)}
                          {cited ? " · citada" : " · consultada"}
                        </p>
                      </div>
                    </li>
                  );
                })}
              </ol>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
