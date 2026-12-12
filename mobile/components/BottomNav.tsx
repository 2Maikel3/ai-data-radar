"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { Icon } from "@/components/ui";

const ITEMS = [
  { href: "/", label: "Feed", icon: "home" },
  { href: "/buscar", label: "Buscar", icon: "search" },
  { href: "/tendencias", label: "Tendencias", icon: "trend" },
  { href: "/alertas", label: "Alertas", icon: "bell" },
  { href: "/digest", label: "Digest", icon: "doc" },
  { href: "/biblioteca", label: "Biblioteca", icon: "bookmark" },
] as const;

export function BottomNav() {
  const pathname = usePathname();
  return (
    <nav
      aria-label="Secciones"
      className="nav-safe fixed inset-x-0 bottom-0 z-20 border-t border-stone-200 bg-white/95 backdrop-blur dark:border-stone-800 dark:bg-stone-950/95"
    >
      <ul className="mx-auto grid max-w-2xl grid-cols-6">
        {ITEMS.map((item) => {
          const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
          return (
            <li key={item.href}>
              <Link
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={`flex flex-col items-center gap-0.5 py-2 text-[0.68rem] ${
                  active
                    ? "text-indigo-600 dark:text-indigo-300"
                    : "text-stone-500 dark:text-stone-400"
                }`}
              >
                <Icon name={item.icon} className="h-5 w-5" />
                {item.label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
