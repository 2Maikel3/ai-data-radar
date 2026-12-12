import Link from "next/link";

import { DocumentList } from "@/components/DocumentCard";
import { LIBRARY_LABELS, library, type LibraryStatus } from "@/lib/radar";
import { ownerClient } from "@/lib/session";

export default async function LibraryPage({ searchParams }: PageProps<"/biblioteca">) {
  const params = await searchParams;
  const asked = Array.isArray(params.estado) ? params.estado[0] : params.estado;
  const status = asked && asked in LIBRARY_LABELS ? (asked as LibraryStatus) : undefined;
  const { supabase } = await ownerClient();
  const docs = await library(supabase, status);

  const chip = (on: boolean) =>
    `shrink-0 rounded-full border px-3 py-1 text-sm ${
      on
        ? "border-indigo-600 bg-indigo-600 text-white"
        : "border-stone-200 bg-white dark:border-stone-800 dark:bg-stone-900"
    }`;

  return (
    <>
      <h1 className="mb-1 text-xl font-bold">Biblioteca</h1>
      <p className="mb-3 text-sm text-stone-500 dark:text-stone-400">
        Solo lectura: guarda y cambia el estado desde el panel de tu Mac.
      </p>
      <div className="-mx-4 mb-4 flex gap-2 overflow-x-auto px-4 pb-1">
        <Link href="/biblioteca" className={chip(!status)}>
          Todo
        </Link>
        {(Object.keys(LIBRARY_LABELS) as LibraryStatus[]).map((s) => (
          <Link key={s} href={`/biblioteca?estado=${s}`} className={chip(status === s)}>
            {LIBRARY_LABELS[s]}
          </Link>
        ))}
      </div>
      <DocumentList docs={docs} empty="No hay nada guardado todavía." />
    </>
  );
}
