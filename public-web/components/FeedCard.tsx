import { Icon, formatDate } from "@/components/ui";
import type { ContentType, PublicDocument } from "@/lib/data";

const TYPE_STYLE: Record<ContentType, { label: string; badge: string }> = {
  research: { label: "Investigación", badge: "bg-violet-100 text-violet-800 dark:bg-violet-950 dark:text-violet-200" },
  release: { label: "Release", badge: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200" },
  model: { label: "Modelo", badge: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-200" },
  article: { label: "Artículo", badge: "bg-sky-100 text-sky-800 dark:bg-sky-950 dark:text-sky-200" },
};

export function FeedCard({ doc }: { doc: PublicDocument }) {
  const style = TYPE_STYLE[doc.contentType] ?? TYPE_STYLE.article;
  return (
    <article className="rounded-2xl border border-stone-200 bg-white p-4 shadow-sm dark:border-stone-800 dark:bg-stone-900">
      <header className="mb-2 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-sm">
        <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${style.badge}`}>{style.label}</span>
        <time className="text-stone-500 dark:text-stone-400">{formatDate(doc.date)}</time>
        {doc.contentType === "research" && (
          <span className="text-xs text-stone-500 dark:text-stone-400">Preprint · sin revisión por pares</span>
        )}
      </header>
      <h2 className="text-[1.05rem] font-semibold leading-snug">
        {doc.url ? (
          <a href={doc.url} target="_blank" rel="noopener noreferrer" className="hover:text-indigo-600 dark:hover:text-indigo-300">
            {doc.title}
            <Icon name="external" className="ml-1 inline h-3.5 w-3.5 align-baseline opacity-50" />
          </a>
        ) : (
          doc.title
        )}
      </h2>
      {doc.aiSummary ? (
        <div className="mt-3 rounded-xl bg-indigo-50 px-3 py-2.5 text-[0.95rem] dark:bg-indigo-950/60">
          <p className="mb-1 flex items-center gap-1 text-xs font-medium text-indigo-700 dark:text-indigo-300">
            <Icon name="sparkles" className="h-3.5 w-3.5" />
            Resumen IA (interpretación, no el texto del autor)
          </p>
          <p className="text-stone-800 dark:text-stone-200">{doc.aiSummary}</p>
        </div>
      ) : (
        doc.excerpt && <p className="mt-3 text-[0.95rem] text-stone-600 dark:text-stone-300">{doc.excerpt}</p>
      )}
      {doc.categories.length > 0 && (
        <ul className="mt-3 flex flex-wrap gap-1.5">
          {doc.categories.map((c) => (
            <li key={c.slug} className="rounded-full border border-stone-200 px-2 py-0.5 text-xs text-stone-600 dark:border-stone-700 dark:text-stone-400">
              {c.name}
            </li>
          ))}
        </ul>
      )}
    </article>
  );
}
