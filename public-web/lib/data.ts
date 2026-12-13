// Read-only access to the public_* tables with the anonymous Supabase key.
// RLS lets the anon role read only those three tables; nothing here is personal.
import { createClient } from "@supabase/supabase-js";

export type ContentType = "research" | "release" | "model" | "article";

export const TYPE_LABELS: Record<ContentType, string> = {
  research: "Investigación",
  release: "Releases",
  model: "Modelos",
  article: "Artículos",
};
export const CONTENT_TYPES = Object.keys(TYPE_LABELS) as ContentType[];
export const PAGE_SIZE = 20;
export const MAX_PAGE = 30;
export const TREND_PERIODS = [7, 14, 30] as const;
/** Pages are rebuilt at most this often, which caps the load on the free database. */
export const REVALIDATE_SECONDS = 3600;

export interface PublicDocument {
  id: string;
  title: string;
  url: string | null;
  contentType: ContentType;
  date: string;
  excerpt: string | null;
  aiSummary: string | null;
  categories: { slug: string; name: string }[];
}

export interface PublicTrend {
  name: string;
  entityType: string;
  current: number;
  previous: number;
  examples: { id: string; title: string; url: string | null }[];
}

type Row = Record<string, unknown>;

function client() {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
  if (!url || !key) throw new Error("Faltan las variables NEXT_PUBLIC_SUPABASE_* (ver .env.example)");
  return createClient(url, key, { auth: { persistSession: false, autoRefreshToken: false } });
}

export function parseType(raw: string): ContentType | "todo" | null {
  if (raw === "todo") return "todo";
  return CONTENT_TYPES.includes(raw as ContentType) ? (raw as ContentType) : null;
}

export function parsePage(raw: string): number | null {
  if (!/^\d{1,3}$/.test(raw)) return null;
  const page = Number(raw);
  return page >= 1 && page <= MAX_PAGE ? page : null;
}

export function mapDocument(row: Row): PublicDocument {
  const categories = Array.isArray(row.categories) ? (row.categories as Row[]) : [];
  return {
    id: String(row.id),
    title: String(row.title ?? ""),
    url: (row.url as string | null) ?? null,
    contentType: row.content_type as ContentType,
    date: String(row.moment),
    excerpt: (row.excerpt as string | null) ?? null,
    aiSummary: (row.ai_summary as string | null) ?? null,
    categories: categories
      .map((c) => ({ slug: String(c.slug), name: String(c.name) }))
      .sort((a, b) => a.name.localeCompare(b.name, "es")),
  };
}

export function mapTrend(row: Row): PublicTrend {
  const examples = Array.isArray(row.examples) ? (row.examples as Row[]) : [];
  return {
    name: String(row.name),
    entityType: String(row.entity_type),
    current: Number(row.current_count ?? 0),
    previous: Number(row.previous_count ?? 0),
    examples: examples.map((e) => ({
      id: String(e.id),
      title: String(e.title),
      url: (e.url as string | null) ?? null,
    })),
  };
}

export async function feed(type: ContentType | "todo", page: number) {
  let query = client().from("public_documents").select("*");
  if (type !== "todo") query = query.eq("content_type", type);
  const from = (page - 1) * PAGE_SIZE;
  // One extra row tells whether there is a next page without a count query.
  const { data, error } = await query.order("moment", { ascending: false }).range(from, from + PAGE_SIZE);
  if (error) throw new Error(error.message);
  const rows = (data ?? []) as Row[];
  return { items: rows.slice(0, PAGE_SIZE).map(mapDocument), hasMore: rows.length > PAGE_SIZE };
}

export async function trends(days: number) {
  const { data, error } = await client()
    .from("public_trends")
    .select("*")
    .eq("period_days", days)
    .order("rank");
  if (error) throw new Error(error.message);
  return ((data ?? []) as Row[]).map(mapTrend);
}

export async function digestNames() {
  const { data, error } = await client()
    .from("public_digests")
    .select("name")
    .order("name", { ascending: false })
    .limit(12);
  if (error) throw new Error(error.message);
  return ((data ?? []) as Row[]).map((r) => String(r.name));
}

export async function digest(name: string) {
  const { data, error } = await client()
    .from("public_digests")
    .select("name,markdown")
    .eq("name", name)
    .maybeSingle();
  if (error) throw new Error(error.message);
  return data as { name: string; markdown: string } | null;
}

export const WEEK_NAME = /^\d{4}-W\d{2}$/;
