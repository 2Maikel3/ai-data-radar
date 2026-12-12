export type ContentType = "research" | "release" | "model" | "article";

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

export interface Note {
  id: string;
  content: string;
  created_at: string;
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
  library: { status: LibraryStatus; saved_at: string } | null;
  notes: Note[];
  relevance: Relevance | null;
}

export interface Relevance {
  score: number;
  components: Record<string, number | null>;
  method: "heuristic";
}

export const RELEVANCE_LABELS: Record<string, string> = {
  novelty: "frescura",
  impact: "impacto (versión)",
  ai_data: "tema IA/datos",
  applicability: "aplicabilidad",
  evidence: "tipo de fuente",
  interest: "tu interés",
};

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
  library?: "any" | LibraryStatus;
  sort?: "recent" | "relevance";
  limit?: number;
  offset?: number;
}

export function fetchDocuments(query: DocumentQuery, signal?: AbortSignal) {
  const params = new URLSearchParams();
  if (query.contentType) params.set("content_type", query.contentType);
  if (query.category) params.set("category", query.category);
  if (query.q?.trim()) params.set("q", query.q.trim());
  if (query.library) params.set("library", query.library);
  if (query.sort) params.set("sort", query.sort);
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
  kind: "daily" | "weekly" = "daily",
): Promise<Digest | null> {
  const path = kind === "weekly" ? "/api/digest/weekly/latest" : "/api/digest/latest";
  const response = await fetch(path, {
    signal,
    cache: "no-store",
  });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
  const body = await response.json();
  return { date: body.date ?? body.week, markdown: body.markdown } as Digest;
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

async function send<T>(
  path: string,
  method: "PUT" | "POST" | "DELETE",
  body?: unknown,
): Promise<T> {
  const response = await fetch(path, {
    method,
    headers: body === undefined ? undefined : { "content-type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: "no-store",
  });
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const data = (await response.json()) as { detail?: unknown };
      if (typeof data.detail === "string") detail = data.detail;
    } catch {
      // keep the status text
    }
    throw new Error(detail);
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

export const setLibraryStatus = (id: string, status: LibraryStatus) =>
  send<RadarDocument>(`/api/documents/${id}/library`, "PUT", { status });

export const removeFromLibrary = (id: string) =>
  send<RadarDocument>(`/api/documents/${id}/library`, "DELETE");

export const addNote = (id: string, content: string) =>
  send<RadarDocument>(`/api/documents/${id}/notes`, "POST", { content });

export const deleteNote = (noteId: string) =>
  send<void>(`/api/notes/${noteId}`, "DELETE");

export interface Trend {
  name: string;
  entity_type: string;
  current: number;
  previous: number;
  delta: number;
  is_new: boolean;
  examples: { id: string; title: string; url: string | null }[];
}

export const fetchTrends = (days: number, signal?: AbortSignal) =>
  getJson<Trend[]>(`/api/trends?days=${days}`, signal);

export interface AlertGroup {
  name: string;
  count: number;
  documents: RadarDocument[];
}

export const fetchAlerts = (days: number, signal?: AbortSignal) =>
  getJson<AlertGroup[]>(`/api/alerts?days=${days}`, signal);

export interface JobStatus {
  last_run_at: string | null;
  stale: boolean;
  failed: string[];
  tasks: { name: string; status: string; summary: string }[];
}

export const fetchJobStatus = (signal?: AbortSignal) =>
  getJson<JobStatus>("/api/status", signal);
