import { DocumentList } from "@/components/DocumentCard";
import { Pager } from "@/components/Pager";
import { TypeFilter } from "@/components/TypeFilter";
import { PAGE_SIZE, parsePage, parseType, recentDocuments } from "@/lib/radar";
import { ownerClient } from "@/lib/session";

export default async function FeedPage({ searchParams }: PageProps<"/">) {
  const params = await searchParams;
  const type = parseType(first(params.tipo));
  const page = parsePage(first(params.pagina));
  const { supabase } = await ownerClient();
  const { items } = await recentDocuments(supabase, { type, page });
  return (
    <>
      <h1 className="mb-3 text-xl font-bold">Lo último</h1>
      <TypeFilter basePath="/" active={type} />
      <DocumentList docs={items} empty="No hay documentos todavía." />
      <Pager basePath="/" page={page} hasMore={items.length === PAGE_SIZE} params={{ tipo: type }} />
    </>
  );
}

function first(value: string | string[] | undefined) {
  return Array.isArray(value) ? value[0] : value;
}
