import { describe, expect, it } from "vitest";

import {
  cleanQuery,
  groupAlerts,
  mapDocument,
  mapTrend,
  parsePage,
  parseType,
} from "@/lib/radar";

const base = {
  id: "d1",
  title: "Better RAG",
  abstract: "text",
  content_type: "research",
  canonical_url: "https://example.org/x",
  published_at: "2026-12-10T00:00:00+00:00",
  discovered_at: "2026-12-11T00:00:00+00:00",
};

describe("mapDocument", () => {
  it("sorts categories and picks the latest digest summary", () => {
    const doc = mapDocument({
      ...base,
      document_categories: [
        { categories: { slug: "z", name: "Zeta" } },
        { categories: { slug: "a", name: "Álgebra" } },
      ],
      ai_analyses: [
        {
          analysis_type: "digest_summary",
          structured_output: { summary: "old" },
          model_name: "m1",
          created_at: "2026-12-01",
        },
        {
          analysis_type: "digest_summary",
          structured_output: { summary: " new " },
          model_name: "m2",
          created_at: "2026-12-05",
        },
        {
          analysis_type: "other",
          structured_output: { summary: "ignored" },
          model_name: "m3",
          created_at: "2026-12-09",
        },
      ],
      user_library: [{ status: "reading", saved_at: "2026-12-11" }],
    });
    expect(doc.categories.map((c) => c.slug)).toEqual(["a", "z"]);
    expect(doc.aiSummary).toEqual({ text: "new", modelName: "m2" });
    expect(doc.library).toEqual({ status: "reading", savedAt: "2026-12-11" });
  });

  it("keeps unknowns as null and accepts a single embedded object", () => {
    const doc = mapDocument({
      ...base,
      abstract: null,
      canonical_url: null,
      published_at: null,
      document_categories: [],
      ai_analyses: [],
      user_library: { status: "understood", saved_at: "2026-12-11" },
    });
    expect(doc.abstract).toBeNull();
    expect(doc.url).toBeNull();
    expect(doc.publishedAt).toBeNull();
    expect(doc.aiSummary).toBeNull();
    expect(doc.library?.status).toBe("understood");
  });

  it("ignores an empty summary", () => {
    const doc = mapDocument({
      ...base,
      ai_analyses: [
        {
          analysis_type: "digest_summary",
          structured_output: { summary: "  " },
          model_name: "m",
          created_at: "2026-12-05",
        },
      ],
    });
    expect(doc.aiSummary).toBeNull();
  });
});

describe("groupAlerts", () => {
  const row = (alert: string, id: string, position: number, total: number) => ({
    alert_name: alert,
    position,
    total,
    computed_at: "2026-12-12T06:00:00+00:00",
    documents: { ...base, id },
  });

  it("groups by alert, orders by position and the biggest alert first", () => {
    const groups = groupAlerts([
      row("Small", "s1", 0, 1),
      row("Big", "b2", 1, 5),
      row("Big", "b1", 0, 5),
    ]);
    expect(groups.map((g) => g.name)).toEqual(["Big", "Small"]);
    expect(groups[0].documents.map((d) => d.id)).toEqual(["b1", "b2"]);
    expect(groups[0].total).toBe(5);
  });

  it("returns nothing for no rows", () => {
    expect(groupAlerts([])).toEqual([]);
  });
});

describe("mapTrend", () => {
  it("maps the radar_trends row", () => {
    expect(
      mapTrend({
        entity_id: "e1",
        name: "DuckDB",
        entity_type: "tool",
        current_count: 4,
        previous_count: 1,
        examples: [{ id: "d1", title: "T", url: null }],
      }),
    ).toEqual({
      entityId: "e1",
      name: "DuckDB",
      entityType: "tool",
      current: 4,
      previous: 1,
      examples: [{ id: "d1", title: "T", url: null }],
    });
  });
});

describe("input parsing", () => {
  it("cleans search text", () => {
    expect(cleanQuery("  rag; DROP (x)  ")).toBe("rag DROP x");
    expect(cleanQuery('"time series" -llm')).toBe('"time series" -llm');
    expect(cleanQuery("a")).toBeNull();
    expect(cleanQuery(undefined)).toBeNull();
    expect(cleanQuery("x".repeat(500))?.length).toBe(200);
  });

  it("accepts only known content types", () => {
    expect(parseType("research")).toBe("research");
    expect(parseType("nope")).toBeUndefined();
  });

  it("bounds the page number", () => {
    expect(parsePage("3")).toBe(3);
    expect(parsePage("-2")).toBe(1);
    expect(parsePage("abc")).toBe(1);
    expect(parsePage("99999")).toBe(500);
    expect(parsePage(undefined)).toBe(1);
  });
});
