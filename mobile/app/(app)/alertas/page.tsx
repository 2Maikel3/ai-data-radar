import { DocumentList } from "@/components/DocumentCard";
import { formatDate } from "@/components/ui";
import { alerts } from "@/lib/radar";
import { ownerClient } from "@/lib/session";

export default async function AlertsPage() {
  const { supabase } = await ownerClient();
  const groups = await alerts(supabase);
  const computed = groups[0]?.computedAt ?? null;
  return (
    <>
      <h1 className="mb-1 text-xl font-bold">Alertas</h1>
      <p className="mb-4 text-sm text-stone-500 dark:text-stone-400">
        Coincidencias de las últimas dos semanas con las palabras y autores de
        config/alerts.toml{computed ? `, calculadas el ${formatDate(computed)}` : ""}.
      </p>
      {groups.length === 0 ? (
        <p className="py-10 text-center text-stone-500">Sin coincidencias.</p>
      ) : (
        <div className="flex flex-col gap-3">
          {groups.map((group) => (
            <details
              key={group.name}
              className="rounded-2xl border border-stone-200 bg-white dark:border-stone-800 dark:bg-stone-900"
            >
              <summary className="flex cursor-pointer items-center gap-2 px-4 py-3 font-semibold">
                {group.name}
                <span className="ml-auto rounded-full bg-indigo-100 px-2.5 py-0.5 text-sm text-indigo-800 dark:bg-indigo-950 dark:text-indigo-200">
                  {group.total}
                </span>
              </summary>
              <div className="px-3 pb-3">
                <DocumentList docs={group.documents} empty="" />
                {group.total > group.documents.length && (
                  <p className="mt-2 text-center text-sm text-stone-500">
                    Se muestran {group.documents.length} de {group.total}.
                  </p>
                )}
              </div>
            </details>
          ))}
        </div>
      )}
    </>
  );
}
