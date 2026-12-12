import Link from "next/link";
import ReactMarkdown from "react-markdown";

import { latestDigests } from "@/lib/radar";
import { ownerClient } from "@/lib/session";

export default async function DigestPage({ searchParams }: PageProps<"/digest">) {
  const params = await searchParams;
  const kind = (Array.isArray(params.tipo) ? params.tipo[0] : params.tipo) === "weekly" ? "weekly" : "daily";
  const { supabase } = await ownerClient();
  const digests = await latestDigests(supabase, kind, 7);
  const wanted = Array.isArray(params.fecha) ? params.fecha[0] : params.fecha;
  const current = digests.find((d) => d.name === wanted) ?? digests[0];

  const tab = (on: boolean) =>
    `rounded-full border px-3 py-1 text-sm ${
      on
        ? "border-indigo-600 bg-indigo-600 text-white"
        : "border-stone-200 bg-white dark:border-stone-800 dark:bg-stone-900"
    }`;

  return (
    <>
      <h1 className="mb-3 text-xl font-bold">Digest</h1>
      <div className="mb-3 flex gap-2">
        <Link href="/digest" className={tab(kind === "daily")}>
          Diario
        </Link>
        <Link href="/digest?tipo=weekly" className={tab(kind === "weekly")}>
          Semanal
        </Link>
      </div>
      {digests.length > 1 && (
        <div className="-mx-4 mb-4 flex gap-2 overflow-x-auto px-4 pb-1">
          {digests.map((d) => (
            <Link
              key={d.name}
              href={`/digest?tipo=${kind}&fecha=${d.name}`}
              className={`shrink-0 ${tab(d.name === current?.name)}`}
            >
              {d.name}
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
        <p className="py-10 text-center text-stone-500">Aún no hay digests en la nube.</p>
      )}
    </>
  );
}
