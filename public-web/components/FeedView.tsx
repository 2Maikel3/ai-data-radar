import Link from "next/link";

import { FeedCard } from "@/components/FeedCard";
import { buttonGhost } from "@/components/ui";
import { CONTENT_TYPES, TYPE_LABELS, feed, type ContentType } from "@/lib/data";

const chip = (on: boolean) =>
  `shrink-0 rounded-full border px-3 py-1 text-sm ${
    on
      ? "border-indigo-600 bg-indigo-600 text-white"
      : "border-stone-200 bg-white text-stone-700 dark:border-stone-800 dark:bg-stone-900 dark:text-stone-300"
  }`;

const href = (type: string, page: number) => (type === "todo" && page === 1 ? "/" : `/f/${type}/${page}`);

export async function FeedView({ type, page }: { type: ContentType | "todo"; page: number }) {
  const { items, hasMore } = await feed(type, page);
  return (
    <>
      <h1 className="mb-3 text-xl font-bold">Lo último</h1>
      <div className="-mx-4 mb-4 flex gap-2 overflow-x-auto px-4 pb-1">
        <Link href="/" className={chip(type === "todo")}>
          Todo
        </Link>
        {CONTENT_TYPES.map((t) => (
          <Link key={t} href={href(t, 1)} className={chip(type === t)}>
            {TYPE_LABELS[t]}
          </Link>
        ))}
      </div>
      {items.length === 0 ? (
        <p className="py-10 text-center text-stone-500">No hay más documentos.</p>
      ) : (
        <div className="flex flex-col gap-3">
          {items.map((doc) => (
            <FeedCard key={doc.id} doc={doc} />
          ))}
        </div>
      )}
      {(page > 1 || hasMore) && (
        <div className="mt-5 flex items-center justify-between">
          {page > 1 ? (
            <Link href={href(type, page - 1)} className={buttonGhost}>
              Anteriores
            </Link>
          ) : (
            <span />
          )}
          <span className="text-sm text-stone-500">Página {page}</span>
          {hasMore ? (
            <Link href={href(type, page + 1)} className={buttonGhost}>
              Siguientes
            </Link>
          ) : (
            <span />
          )}
        </div>
      )}
    </>
  );
}
