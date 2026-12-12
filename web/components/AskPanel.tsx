"use client";

import { useState } from "react";

import { askQuestion, type Answer } from "@/lib/api";

const EXAMPLES = [
  "¿Qué hay de nuevo en modelos para generar vídeo?",
  "¿Qué cambió en las últimas versiones de scikit-learn?",
  "¿Qué trabajos hay sobre detección de anomalías en series temporales?",
];

function formatDate(value: string | null): string {
  if (!value) return "fecha desconocida";
  return new Date(value).toLocaleDateString("es-ES", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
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
      setError(e instanceof Error ? e.message : "error desconocido");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="space-y-4">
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
          placeholder="Pregunta algo sobre lo que has recopilado…"
          maxLength={500}
          className="flex-1 rounded-md border border-neutral-300 bg-transparent px-3 py-2 dark:border-neutral-700"
        />
        <button
          type="submit"
          disabled={busy || question.trim().length < 3}
          className="rounded-md bg-neutral-900 px-4 py-2 text-sm text-white disabled:opacity-50 dark:bg-neutral-100 dark:text-neutral-900"
        >
          {busy ? "Pensando…" : "Preguntar"}
        </button>
      </form>

      {!result && !busy && !error && (
        <div className="text-sm text-neutral-500">
          <p className="mb-2">
            Responde usando solo los documentos del radar y cita sus fuentes.
            La primera pregunta tarda unos segundos mientras arranca el modelo local.
          </p>
          <ul className="flex flex-wrap gap-2">
            {EXAMPLES.map((example) => (
              <li key={example}>
                <button
                  onClick={() => {
                    setQuestion(example);
                    void ask(example);
                  }}
                  className="rounded-full border border-neutral-300 px-3 py-1 hover:bg-neutral-100 dark:border-neutral-700 dark:hover:bg-neutral-800"
                >
                  {example}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {error && (
        <div role="alert" className="rounded-md border border-red-300 bg-red-50 p-3 text-sm text-red-800 dark:border-red-900 dark:bg-red-950 dark:text-red-200">
          {error}
        </div>
      )}

      {result && (
        <div className="space-y-4">
          <div className="rounded-lg border border-neutral-200 p-4 dark:border-neutral-800">
            <p className="mb-2 text-xs font-medium uppercase tracking-wide text-neutral-500">
              Respuesta (IA{result.model_name ? `, ${result.model_name}` : ""}) · interpretación de las fuentes
            </p>
            <p className="whitespace-pre-wrap leading-relaxed">{result.answer}</p>
          </div>
          {result.sources.length > 0 && (
            <div>
              <h2 className="mb-2 text-xs font-semibold uppercase tracking-wide text-neutral-500">
                Fuentes (la más reciente primero)
              </h2>
              <ol className="space-y-2">
                {result.sources.map((doc, index) => (
                  <li
                    key={doc.id}
                    className={`rounded-md border p-3 text-sm ${
                      result.cited.includes(index + 1)
                        ? "border-neutral-400 dark:border-neutral-600"
                        : "border-neutral-200 opacity-70 dark:border-neutral-800"
                    }`}
                  >
                    <span className="mr-2 font-mono text-neutral-500">[{index + 1}]</span>
                    {doc.url ? (
                      <a href={doc.url} target="_blank" rel="noopener noreferrer" className="font-medium underline">
                        {doc.title}
                      </a>
                    ) : (
                      <span className="font-medium">{doc.title}</span>
                    )}
                    <span className="ml-2 text-neutral-500">
                      {doc.content_type} · {formatDate(doc.published_at ?? doc.discovered_at)}
                    </span>
                  </li>
                ))}
              </ol>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
