import Link from "next/link";
import ReactMarkdown from "react-markdown";

import { digest, digestNames } from "@/lib/data";

export async function DigestView({ name }: { name?: string }) {
  const names = await digestNames();
  const current = await digest(name ?? names[0] ?? "");
  return (
    <>
      <h1 className="mb-3 text-xl font-bold">Resumen semanal</h1>
      {names.length > 1 && (
        <div className="-mx-4 mb-4 flex gap-2 overflow-x-auto px-4 pb-1">
          {names.map((n) => (
            <Link
              key={n}
              href={n === names[0] ? "/digest" : `/digest/${n}`}
              className={`shrink-0 rounded-full border px-3 py-1 text-sm ${
                n === current?.name
                  ? "border-indigo-600 bg-indigo-600 text-white"
                  : "border-stone-200 bg-white dark:border-stone-800 dark:bg-stone-900"
              }`}
            >
              {n}
            </Link>
          ))}
        </div>
      )}
      {current ? (
        <article className="prose-radar break-words text-[1.02rem]">
          <ReactMarkdown
            components={{
              a: ({ href, children }) => (
                <a href={href} target="_blank" rel="noopener noreferrer">
                  {children}
                </a>
              ),
            }}
          >
            {current.markdown}
          </ReactMarkdown>
        </article>
      ) : (
        <p className="py-10 text-center text-stone-500">Aún no hay resumen semanal.</p>
      )}
    </>
  );
}
