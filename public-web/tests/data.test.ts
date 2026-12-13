import { describe, expect, it } from "vitest";

import { WEEK_NAME, mapDocument, mapTrend, parsePage, parseType } from "@/lib/data";

describe("mapDocument", () => {
  it("maps a public row and sorts categories", () => {
    const doc = mapDocument({
      id: "d1",
      title: "T",
      url: null,
      content_type: "research",
      moment: "2026-12-10T00:00:00+00:00",
      excerpt: "short",
      ai_summary: null,
      categories: [
        { slug: "z", name: "Zeta" },
        { slug: "a", name: "Álgebra" },
      ],
    });
    expect(doc.categories.map((c) => c.slug)).toEqual(["a", "z"]);
    expect(doc.url).toBeNull();
    expect(doc.aiSummary).toBeNull();
    expect(doc.excerpt).toBe("short");
  });

  it("tolerates missing categories", () => {
    expect(mapDocument({ id: "d", title: "x", content_type: "article", moment: "2026-12-10" }).categories).toEqual([]);
  });
});

describe("mapTrend", () => {
  it("maps counts and examples", () => {
    expect(
      mapTrend({
        name: "DuckDB",
        entity_type: "database",
        current_count: 3,
        previous_count: 0,
        examples: [{ id: "1", title: "A", url: "https://x.example" }],
      }),
    ).toEqual({
      name: "DuckDB",
      entityType: "database",
      current: 3,
      previous: 0,
      examples: [{ id: "1", title: "A", url: "https://x.example" }],
    });
  });
});

describe("route parameters", () => {
  it("accepts only known types", () => {
    expect(parseType("todo")).toBe("todo");
    expect(parseType("research")).toBe("research");
    expect(parseType("../etc")).toBeNull();
  });

  it("bounds the page", () => {
    expect(parsePage("1")).toBe(1);
    expect(parsePage("30")).toBe(30);
    expect(parsePage("31")).toBeNull();
    expect(parsePage("0")).toBeNull();
    expect(parsePage("abc")).toBeNull();
    expect(parsePage("1e3")).toBeNull();
  });

  it("validates week names", () => {
    expect(WEEK_NAME.test("2026-W50")).toBe(true);
    expect(WEEK_NAME.test("2026-50")).toBe(false);
    expect(WEEK_NAME.test("x'; drop")).toBe(false);
  });
});
