export type ContentType = "research" | "release" | "model";

export interface Category {
  slug: string;
  name: string;
}

export interface AISummary {
  text: string;
  provider: string;
  model_name: string;
  created_at: string;
  kind: "ai_interpretation";
}

export interface RadarDocument {
  id: string;
  title: string;
  content_type: ContentType;
  abstract: string | null;
  has_text: boolean;
  url: string | null;
  published_at: string | null;
  discovered_at: string;
  categories: Category[];
  ai_summary: AISummary | null;
}

export interface DocumentPage {
  items: RadarDocument[];
  total: number;
  limit: number;
  offset: number;
}

export interface CategoryCount extends Category {
  count: number;
}

export interface SourceStatus {
  name: string;
  last_success_at: string | null;
  last_run_status: string | null;
  last_run_finished_at: string | null;
}

export interface Stats {
  documents_by_type: Partial<Record<ContentType, number>>;
  sources: SourceStatus[];
}

export interface Digest {
  date: string;
  markdown: string;
}

async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(path, { signal, cache: "no-store" });
  if (!response.ok) {
    throw new Error(`${response.status} ${response.statusText}`);
  }
  return (await response.json()) as T;
}

export interface DocumentQuery {
  contentType?: ContentType;
  category?: string;
  q?: string;
  limit?: number;
  offset?: number;
}

export function fetchDocuments(query: DocumentQuery, signal?: AbortSignal) {
  const params = new URLSearchParams();
  if (query.contentType) params.set("content_type", query.contentType);
  if (query.category) params.set("category", query.category);
  if (query.q?.trim()) params.set("q", query.q.trim());
  params.set("limit", String(query.limit ?? 20));
  params.set("offset", String(query.offset ?? 0));
  return getJson<DocumentPage>(`/api/documents?${params}`, signal);
}

export const fetchCategories = (signal?: AbortSignal) =>
  getJson<CategoryCount[]>("/api/categories", signal);

export const fetchStats = (signal?: AbortSignal) =>
  getJson<Stats>("/api/stats", signal);

export async function fetchLatestDigest(
  signal?: AbortSignal,
): Promise<Digest | null> {
  const response = await fetch("/api/digest/latest", {
    signal,
    cache: "no-store",
  });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
  return (await response.json()) as Digest;
}

export async function summarizeDocument(
  id: string,
  force = false,
): Promise<RadarDocument> {
  const response = await fetch(
    `/api/documents/${id}/summary${force ? "?force=true" : ""}`,
    { method: "POST", cache: "no-store" },
  );
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body = (await response.json()) as { detail?: string };
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      // keep the status text
    }
    throw new Error(detail);
  }
  return (await response.json()) as RadarDocument;
}

export interface Answer {
  answer: string;
  keywords: string[];
  sources: RadarDocument[];
  cited: number[];
  model_name: string | null;
  kind: string;
}

export async function askQuestion(question: string): Promise<Answer> {
  const response = await fetch("/api/ask", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ question }),
    cache: "no-store",
  });
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      // keep the status text
    }
    throw new Error(detail);
  }
  return (await response.json()) as Answer;
}
