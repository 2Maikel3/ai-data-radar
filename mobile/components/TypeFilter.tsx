import Link from "next/link";

import { CONTENT_TYPES, TYPE_LABELS, type ContentType } from "@/lib/radar";

export function TypeFilter({
  basePath,
  active,
  extra = {},
}: {
  basePath: string;
  active?: ContentType;
  extra?: Record<string, string>;
}) {
  const href = (type?: ContentType) => {
    const params = new URLSearchParams(extra);
    if (type) params.set("tipo", type);
    const qs = params.toString();
    return qs ? `${basePath}?${qs}` : basePath;
  };
  const chip = (on: boolean) =>
    `shrink-0 rounded-full border px-3 py-1 text-sm ${
      on
        ? "border-indigo-600 bg-indigo-600 text-white"
        : "border-stone-200 bg-white text-stone-700 dark:border-stone-800 dark:bg-stone-900 dark:text-stone-300"
    }`;
  return (
    <div className="-mx-4 mb-4 flex gap-2 overflow-x-auto px-4 pb-1">
      <Link href={href()} className={chip(!active)}>
        Todo
      </Link>
      {CONTENT_TYPES.map((type) => (
        <Link key={type} href={href(type)} className={chip(active === type)}>
          {TYPE_LABELS[type]}
        </Link>
      ))}
    </div>
  );
}
