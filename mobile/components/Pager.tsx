import Link from "next/link";

import { buttonGhost } from "@/components/ui";

export function Pager({
  basePath,
  page,
  hasMore,
  params = {},
}: {
  basePath: string;
  page: number;
  hasMore: boolean;
  params?: Record<string, string | undefined>;
}) {
  const href = (target: number) => {
    const qs = new URLSearchParams();
    for (const [key, value] of Object.entries(params)) if (value) qs.set(key, value);
    if (target > 1) qs.set("pagina", String(target));
    const s = qs.toString();
    return s ? `${basePath}?${s}` : basePath;
  };
  if (page <= 1 && !hasMore) return null;
  return (
    <div className="mt-5 flex items-center justify-between">
      {page > 1 ? (
        <Link href={href(page - 1)} className={buttonGhost}>
          Anteriores
        </Link>
      ) : (
        <span />
      )}
      <span className="text-sm text-stone-500">Página {page}</span>
      {hasMore ? (
        <Link href={href(page + 1)} className={buttonGhost}>
          Siguientes
        </Link>
      ) : (
        <span />
      )}
    </div>
  );
}
