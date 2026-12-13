import type { ReactNode } from "react";

type IconName =
  | "search"
  | "sparkles"
  | "bookmark"
  | "note"
  | "sun"
  | "moon"
  | "chevron"
  | "send"
  | "x"
  | "radar"
  | "home"
  | "trend"
  | "bell"
  | "doc"
  | "logout"
  | "external";

const PATHS: Record<IconName, ReactNode> = {
  search: (
    <>
      <circle cx="11" cy="11" r="7" />
      <path d="m20 20-3.5-3.5" />
    </>
  ),
  sparkles: (
    <>
      <path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8L12 3z" />
      <path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8L19 15z" />
    </>
  ),
  bookmark: <path d="M6 4h12v17l-6-4-6 4V4z" />,
  note: (
    <>
      <path d="M5 4h14v12l-5 5H5V4z" />
      <path d="M14 21v-5h5M8 9h8M8 13h4" />
    </>
  ),
  sun: (
    <>
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </>
  ),
  moon: <path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z" />,
  chevron: <path d="m6 9 6 6 6-6" />,
  send: <path d="M4 12 20 4l-4 16-4-6-8-2z" />,
  x: <path d="M6 6l12 12M18 6 6 18" />,
  home: <path d="M4 11 12 4l8 7v9h-5v-6H9v6H4v-9z" />,
  trend: <path d="M3 17l6-6 4 4 8-8M15 7h6v6" />,
  bell: (
    <>
      <path d="M6 16V11a6 6 0 1 1 12 0v5l2 2H4l2-2z" />
      <path d="M10 20a2 2 0 0 0 4 0" />
    </>
  ),
  doc: (
    <>
      <path d="M6 3h9l4 4v14H6V3z" />
      <path d="M9 12h7M9 16h7M9 8h4" />
    </>
  ),
  logout: <path d="M15 4h4v16h-4M10 8l-4 4 4 4M6 12h10" />,
  external: <path d="M14 4h6v6M20 4l-9 9M18 14v6H4V6h6" />,
  radar: (
    <>
      <circle cx="12" cy="12" r="9" />
      <circle cx="12" cy="12" r="4.5" />
      <path d="M12 12 19 5" />
    </>
  ),
};

export function Icon({ name, className = "h-4 w-4" }: { name: IconName; className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
      aria-hidden="true"
    >
      {PATHS[name]}
    </svg>
  );
}

export function formatDate(value: string | null): string {
  if (!value) return "fecha desconocida";
  return new Date(value).toLocaleDateString("es-ES", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "error desconocido";
}

export const buttonGhost =
  "inline-flex items-center gap-1.5 rounded-lg border border-stone-200 bg-white px-3 py-1.5 text-sm text-stone-700 transition hover:bg-stone-100 disabled:opacity-60 dark:border-stone-800 dark:bg-stone-900 dark:text-stone-300 dark:hover:bg-stone-800";

export const buttonPrimary =
  "inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-500 disabled:opacity-50";

export function ErrorBanner({ children }: { children: ReactNode }) {
  return (
    <div
      role="alert"
      className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 dark:border-red-900 dark:bg-red-950 dark:text-red-200"
    >
      {children}
    </div>
  );
}
