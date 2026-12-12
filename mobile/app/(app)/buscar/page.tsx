import { DocumentList } from "@/components/DocumentCard";
import { Icon, buttonPrimary } from "@/components/ui";
import { Pager } from "@/components/Pager";
import { TypeFilter } from "@/components/TypeFilter";
import { PAGE_SIZE, cleanQuery, parsePage, parseType, searchDocuments } from "@/lib/radar";
import { ownerClient } from "@/lib/session";

export default async function SearchPage({ searchParams }: PageProps<"/buscar">) {
  const params = await searchParams;
  const raw = one(params.q);
  const q = cleanQuery(raw);
  const type = parseType(one(params.tipo));
  const page = parsePage(one(params.pagina));
  const { supabase } = await ownerClient();
  const items = q ? (await searchDocuments(supabase, { q, type, page })).items : [];

  return (
    <>
      <h1 className="mb-3 text-xl font-bold">Buscar</h1>
      <form action="/buscar" className="mb-4 flex gap-2">
        <input
          name="q"
          type="search"
          defaultValue={raw ?? ""}
          placeholder="Palabras del título o resumen"
          aria-label="Buscar"
          className="min-w-0 flex-1 rounded-xl border border-stone-300 bg-white px-3 py-2.5 text-base dark:border-stone-700 dark:bg-stone-900"
        />
        {type && <input type="hidden" name="tipo" value={type} />}
        <button className={buttonPrimary} aria-label="Buscar">
          <Icon name="search" className="h-5 w-5" />
        </button>
      </form>
      {q ? (
        <>
          <TypeFilter basePath="/buscar" active={type} extra={{ q }} />
          <DocumentList docs={items} empty={`Sin resultados para «${q}».`} />
          <Pager
            basePath="/buscar"
            page={page}
            hasMore={items.length === PAGE_SIZE}
            params={{ q, tipo: type }}
          />
        </>
      ) : (
        <p className="text-stone-500 dark:text-stone-400">
          Búsqueda por palabras (no semántica). Usa comillas para una frase y «or» o «-» para
          alternar o excluir.
        </p>
      )}
    </>
  );
}

function one(value: string | string[] | undefined) {
  return Array.isArray(value) ? value[0] : value;
}
