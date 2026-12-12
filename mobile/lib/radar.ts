// Read-only queries against the Supabase copy of the radar.
// Every table is protected by RLS: only the owner (a row in app_owner) sees data.
import type { SupabaseClient } from "@supabase/supabase-js";

export type ContentType = "research" | "release" | "model" | "article";

export type LibraryStatus =
  | "to_review"
  | "reading"
  | "understood"
  | "implemented"
  | "discarded";

export const LIBRARY_LABELS: Record<LibraryStatus, string> = {
  to_review: "Por revisar",
  reading: "Leyendo",
  understood: "Entendido",
  implemented: "Implementado",
  discarded: "Descartado",
};

export const TYPE_LABELS: Record<ContentType, string> = {
  research: "Investigación",
  release: "Releases",
  model: "Modelos",
  article: "Artículos",
};

export const CONTENT_TYPES = Object.keys(TYPE_LABELS) as ContentType[];

export const SUMMARY_ANALYSIS_TYPE = "digest_summary";
export const PAGE_SIZE = 20;

export interface Category {
  slug: string;
  name: string;
}

export interface RadarDocument {
  id: string;
  title: string;
  contentType: ContentType;
  abstract: string | null;
  url: string | null;
  publishedAt: string | null;
  discoveredAt: string;
  categories: Category[];
  aiSummary: { text: string; modelName: string } | null;
  library: { status: LibraryStatus; savedAt: string } | null;
}

export interface Trend {
  entityId: string;
  name: string;
  entityType: string;
  current: number;
  previous: number;
  examples: { id: string; title: string; url: string | null }[];
}

export interface AlertGroup {
  name: string;
  total: number;
  computedAt: string;
  documents: RadarDocument[];
}

export interface Digest {
  name: string;
  kind: "daily" | "weekly";
  markdown: string;
}

// PostgREST embeds: categories through document_categories, the AI summary and
// the library entry. Notes are left out of cards to keep the payload small.
export const DOCUMENT_COLUMNS = [
  "id",
  "title",
  "abstract",
  "content_type",
  "canonical_url",
  "published_at",
  "discovered_at",
  "document_categories(categories(slug,name))",
  "ai_analyses(analysis_type,structured_output,model_name,created_at)",
  "user_library(status,saved_at)",
].join(",");

type Row = Record<string, unknown>;

function asArray(value: unknown): Row[] {
  if (Array.isArray(value)) return value as Row[];
  if (value && typeof value === "object") return [value as Row];
  return [];
}

export function mapDocument(row: Row): RadarDocument {
  const categories = asArray(row.document_categories)
    .flatMap((link) => asArray(link.categories))
    .map((c) => ({ slug: String(c.slug), name: String(c.name) }))
    .sort((a, b) => a.name.localeCompare(b.name, "es"));

  // Latest summary wins, as in the local panel.
  const summaries = asArray(row.ai_analyses)
    .filter((a) => a.analysis_type === SUMMARY_ANALYSIS_TYPE)
    .sort((a, b) => String(a.created_at).localeCompare(String(b.created_at)));
  const latest = summaries.at(-1);
  const output = (latest?.structured_output ?? {}) as Row;
  const summaryText = typeof output.summary === "string" ? output.summary.trim() : "";

  const entry = asArray(row.user_library)[0];

  return {
    id: String(row.id),
    title: String(row.title ?? ""),
    contentType: (row.content_type as ContentType) ?? "article",
    abstract: (row.abstract as string | null) ?? null,
    url: (row.canonical_url as string | null) ?? null,
    publishedAt: (row.published_at as string | null) ?? null,
    discoveredAt: String(row.discovered_at),
    categories,
    aiSummary:
      latest && summaryText
        ? { text: summaryText, modelName: String(latest.model_name ?? "") }
        : null,
    library: entry
      ? { status: entry.status as LibraryStatus, savedAt: String(entry.saved_at) }
      : null,
  };
}

export function mapTrend(row: Row): Trend {
  return {
    entityId: String(row.entity_id),
    name: String(row.name),
    entityType: String(row.entity_type),
    current: Number(row.current_count ?? 0),
    previous: Number(row.previous_count ?? 0),
    examples: asArray(row.examples).map((e) => ({
      id: String(e.id),
      title: String(e.title),
      url: (e.url as string | null) ?? null,
    })),
  };
}

export function groupAlerts(rows: Row[]): AlertGroup[] {
  const groups = new Map<string, AlertGroup & { order: Map<string, number> }>();
  for (const row of rows) {
    const name = String(row.alert_name);
    const docRow = asArray(row.documents)[0];
    let group = groups.get(name);
    if (!group) {
      group = {
        name,
        total: Number(row.total ?? 0),
        computedAt: String(row.computed_at),
        documents: [],
        order: new Map(),
      };
      groups.set(name, group);
    }
    if (docRow) {
      const doc = mapDocument(docRow);
      group.order.set(doc.id, Number(row.position ?? 0));
      group.documents.push(doc);
    }
  }
  return [...groups.values()]
    .map(({ order, ...group }) => ({
      ...group,
      documents: group.documents.sort(
        (a, b) => (order.get(a.id) ?? 0) - (order.get(b.id) ?? 0),
      ),
    }))
    .sort((a, b) => b.total - a.total || a.name.localeCompare(b.name, "es"));
}

/** Words for Postgres websearch_to_tsquery; null when nothing usable is left. */
export function cleanQuery(raw: string | undefined | null): string | null {
  const text = (raw ?? "").replace(/[^\p{L}\p{N}\s"'+.\-]/gu, " ")
    .replace(/\s+/g, " ").trim();
  return text.length >= 2 ? text.slice(0, 200) : null;
}

export function parseType(raw: string | undefined | null): ContentType | undefined {
  return CONTENT_TYPES.includes(raw as ContentType) ? (raw as ContentType) : undefined;
}

export function parsePage(raw: string | undefined | null): number {
  const page = Number.parseInt(raw ?? "1", 10);
  return Number.isFinite(page) && page > 0 ? Math.min(page, 500) : 1;
}

function check<T>(result: { data: T | null; error: { message: string } | null }): T {
  if (result.error) throw new Error(result.error.message);
  return result.data as T;
}

export async function isOwner(client: SupabaseClient, userId: string): Promise<boolean> {
  const rows = check(
    await client.from("app_owner").select("user_id").eq("user_id", userId).limit(1),
  );
  return (rows as unknown as Row[]).length > 0;
}

export async function recentDocuments(
  client: SupabaseClient,
  { type, page = 1 }: { type?: ContentType; page?: number },
) {
  let query = client
    .from("documents")
    .select(DOCUMENT_COLUMNS, { count: "estimated" })
    .eq("status", "active");
  if (type) query = query.eq("content_type", type);
  const from = (page - 1) * PAGE_SIZE;
  const result = await query
    .order("published_at", { ascending: false, nullsFirst: false })
    .order("discovered_at", { ascending: false })
    .range(from, from + PAGE_SIZE - 1);
  const rows = check(result) as unknown as Row[];
  return { items: rows.map(mapDocument), total: result.count ?? null };
}

export async function searchDocuments(
  client: SupabaseClient,
  { q, type, page = 1 }: { q: string; type?: ContentType; page?: number },
) {
  let query = client
    .from("documents")
    .select(DOCUMENT_COLUMNS, { count: "exact" })
    .eq("status", "active")
    .textSearch("search", q, { type: "websearch", config: "simple" });
  if (type) query = query.eq("content_type", type);
  const from = (page - 1) * PAGE_SIZE;
  const result = await query
    .order("published_at", { ascending: false, nullsFirst: false })
    .range(from, from + PAGE_SIZE - 1);
  const rows = check(result) as unknown as Row[];
  return { items: rows.map(mapDocument), total: result.count ?? null };
}

export async function trends(client: SupabaseClient, days: number) {
  const rows = check(await client.rpc("radar_trends", { days, max_rows: 30 }));
  return (rows as unknown as Row[]).map(mapTrend);
}

export async function alerts(client: SupabaseClient) {
  const rows = check(
    await client
      .from("cloud_alert_matches")
      .select(`alert_name,position,total,computed_at,documents(${DOCUMENT_COLUMNS})`)
      .order("alert_name")
      .order("position"),
  );
  return groupAlerts(rows as unknown as Row[]);
}

export async function latestDigests(client: SupabaseClient, kind: Digest["kind"], limit = 7) {
  const rows = check(
    await client
      .from("cloud_digests")
      .select("name,kind,markdown")
      .eq("kind", kind)
      .order("name", { ascending: false })
      .limit(limit),
  );
  return rows as Digest[];
}

export async function library(client: SupabaseClient, status?: LibraryStatus) {
  let query = client
    .from("user_library")
    .select(`status,saved_at,documents(${DOCUMENT_COLUMNS})`);
  if (status) query = query.eq("status", status);
  const rows = check(await query.order("saved_at", { ascending: false }).limit(100));
  return (rows as unknown as Row[])
    .map((row) => asArray(row.documents)[0])
    .filter((doc): doc is Row => Boolean(doc))
    .map(mapDocument);
}
