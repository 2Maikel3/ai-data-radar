# Architecture

## 1. Architectural principles

- Modular monolith.
- Local-first.
- Separation of concerns.
- Provider-independent AI integration.
- Source-independent ingestion contracts.
- Persistent and reproducible processing.
- Incremental complexity.
- Traceability of generated information.

## 2. High-level architecture

### Presentation layer
Next.js, React, TypeScript, Tailwind CSS and shadcn/ui.

Responsibilities:
- Dashboard.
- Radar views.
- Search and filtering.
- Knowledge management.
- Assistant interface.
- Reports and settings.

### Application layer
Python and FastAPI.

Responsibilities:
- HTTP API.
- Request validation.
- Application services.
- Dependency management.
- Authentication when remote access is introduced.

### Data acquisition layer
Python connectors.

Responsibilities:
- Source communication.
- Pagination.
- Rate limits.
- Incremental ingestion.
- Metadata retrieval.

### Intelligence layer
Python modules.

Responsibilities:
- Classification.
- Structured extraction.
- Summarization.
- Ranking.
- Relationship detection.
- Trend analysis.

### Persistence layer
SQLite, SQLAlchemy and Alembic.

Responsibilities:
- Relational persistence.
- Transactions.
- Migrations.
- Search indexing.
- Repository abstractions.

### Background processing
Python jobs scheduled with macOS launchd.

Responsibilities:
- Scheduled ingestion.
- AI processing.
- Reports.
- Maintenance.
- Backups.

## 3. Repository boundaries

backend/app:
- API routes.
- Application services.
- Core configuration.
- API dependencies.

ingestion:
- Connectors.
- Normalizers.
- Deduplication.
- Pipeline orchestration.

intelligence:
- AI providers.
- Classification.
- Extraction.
- Summarization.
- Ranking.
- Relations.
- Prompts and schemas.

database:
- ORM models.
- Repositories.
- Migrations.
- Database configuration.

jobs:
- Ingestion jobs.
- Analysis jobs.
- Reports.
- Maintenance.

web:
- Next.js application.

## 4. Data pipeline

1. Source discovery.
2. Raw acquisition.
3. Source observation persistence.
4. Normalization.
5. Identifier resolution.
6. Deduplication.
7. Classification.
8. Technical extraction.
9. AI analysis.
10. Relevance scoring.
11. Knowledge publication.

Acquisition and AI analysis must be independent.
An AI provider failure must not stop basic ingestion.

## 5. Initial technology decisions

- Python 3.12.
- FastAPI.
- Pydantic.
- SQLAlchemy.
- Alembic.
- SQLite.
- SQLite FTS5.
- Next.js App Router.
- TypeScript.
- Tailwind CSS.
- shadcn/ui.
- Recharts.
- pytest.
- Vitest.
- launchd.

## 6. Database strategy

SQLite is the initial database.

Use:
- WAL mode.
- Foreign key enforcement.
- Explicit transactions.
- Database migrations.
- Indexed query fields.
- FTS5 for textual search.

The application must avoid SQLite-specific assumptions
in business logic where practical.

PostgreSQL migration remains a future option.

## 7. AI architecture

AI providers must be accessed through an abstraction layer.

AI processing must support:
- Structured outputs.
- Versioned prompts.
- Versioned analyses.
- Usage tracking.
- Cost tracking.
- Retry policies.
- Evidence references.

No AI result should silently overwrite an earlier analysis.

## 8. Reliability and security

- Secrets must never be committed.
- External content is untrusted.
- Retrieved content must not override system instructions.
- No automatic execution of downloaded code.
- API calls require timeouts and retry policies.
- Jobs must expose execution status.
- Database backups must be supported.

## 9. Future evolution

Possible future improvements:
- PostgreSQL.
- pgvector.
- Remote deployment.
- PWA.
- Authentication.
- Personal OS integration.

These changes require explicit architectural justification.

## 10. Architecture decisions

ADR-001: Use a modular monolith.
ADR-002: Use SQLite for the local MVP.
ADR-003: Use FastAPI for the backend.
ADR-004: Use Next.js for the frontend.
ADR-005: Use launchd for initial scheduling.
ADR-006: Keep AI provider integration abstract.
ADR-007: Separate ingestion from AI processing.

These decisions are initial architectural decisions and
must be revisited if implementation evidence justifies a change.

## 10. Current implementation (as of 2026-12-12)

What exists today, versus the target design above.

```
 launchd 7:30 / login / wake ──► jobs.ingestion.daily (once a day)
                   │
                   ├─ arXiv connector ───────┐
                   ├─ GitHub Releases ───────┤  normalize ► identifiers ► dedupe
                   ├─ Hugging Face trending ─┘  (provenance + versions kept)
                   │                                   │
                   │                       rule-based classification
                   │                       (no AI: category mappings)
                   │                                   ▼
                   │                        SQLite (WAL) + FTS5 index
                   │                                   ▲            ▲
                   └─ digest step ── Ollama ──► ai_analyses/usage   │
                      (starts on demand, qwen3:4b, stops after)     │
                                                                    │
 Browser ► Next.js :3000 ──/api proxy──► FastAPI :8000 ─────────────┘
           (panel)                       read-only queries, BM25 search,
                                         POST /documents/{id}/summary ─► Ollama
```

### Where a model is used, and where it is not

| Task | Technique | Model? |
|---|---|---|
| Ingestion, normalization, deduplication | Deterministic code, stable identifiers | No |
| Topic classification | Fixed mappings (arXiv category, Hugging Face task, watch list) | No |
| Search and ranking | SQLite FTS5 + BM25 (title weighted 5×, prefix, accent folding) | No |
| Summaries (daily digest and the "Resumir" button) | Local LLM through the `LLMProvider` interface | qwen3:4b (Ollama) |
| Document vectors for semantic retrieval | Local embedding model, vectors stored in `document_embeddings` | qwen3-embedding:0.6b (Ollama) |
| Question answering (RAG, `POST /api/ask`) | Hybrid retrieval (BM25 + vectors, rank fusion), answer with numbered citations | qwen3:4b |

The summarization model was chosen by measurement; see
`docs/benchmarks/summarizers-2026-12-12.md`. It is configurable with
`SUMMARY_MODEL`.

### Search and similarity

Search is lexical, not semantic. A query becomes `"word"* AND "word"*`: every
word must appear (as a prefix) in the title or abstract, accents ignored. Each
user term is quoted, so FTS5 operators typed by the user are plain text.
Results are ordered by BM25 (a TF-IDF-family score: rare words and short
documents weigh more) with the title weighted 5× the abstract, then by date.
Semantic similarity (embeddings) is used by the RAG, not by the keyword box.

### RAG (question answering)

`POST /api/ask`: (1) the model turns the question into English keywords;
(2) BM25 over those keywords and cosine similarity over the question's
embedding each return 20 candidates; (3) reciprocal-rank fusion keeps the
best 6; (4) the model answers in Spanish using only those sources, citing
`[n]`, or says there is not enough information, in which case no sources are
shown. The answer is never stored as fact and is labelled as AI interpretation.
Embeddings are produced by `jobs.maintenance.embed_documents` and by the daily
job (new or changed documents only). Measurements:
`docs/benchmarks/embeddings-2026-12-12.md`.

### Data rules that matter

- AI output is stored as versioned rows (`ai_analyses`, `ai_usage`) and shown
  labelled as AI interpretation; source data is never overwritten by it.
- Ingestion never depends on AI. Without Ollama the digest still lists items
  with an excerpt.
- Ollama is not a boot service: the jobs and the API start it when needed and
  stop it afterwards (the API after 2 minutes idle).
- FTS5 is SQLite-specific (`database/fts.py`); on Postgres it is replaced by a
  `tsvector` index behind the same query function.

### Personal library, relevance and backups

- Library: `PUT/DELETE /api/documents/{id}/library` (status to_review, reading,
  understood, implemented, discarded) and notes (`POST /api/documents/{id}/notes`,
  `DELETE /api/notes/{id}`). Personal data: never touched by ingestion or AI.
- Relevance (`intelligence/ranking/relevance.py`): a 0-100 score from
  rules, no AI, following the proposal (novelty 25, impact 25, AI/data 20,
  applicability 15, evidence 15) plus personal interest learnt from the
  library. A component with no data is `null` and the weights are renormalised;
  nothing is invented. It is an ordering aid (`sort=relevance`), not a quality
  measure; releases tend to rank above preprints because they are fresh,
  versioned and directly usable.
- Backups: `jobs.maintenance.backup_database` (SQLite online backup, integrity
  check, keeps the last 14 automatic copies in `storage/backups/`); it runs
  first in the daily job.

### Added 2026-12-12 (all rule-based, no AI unless stated)

- **More sources**: `config/feeds.toml` lists 15 blogs/newsletters (RSS/Atom) and
  5 Hacker News queries (Algolia API, score threshold). Items become
  `content_type = "article"`, identified by their normalised URL, so the same link
  from two sources is one document. Reddit is skipped (needs OAuth).
- **Entities and trends**: `config/entities.toml` is a dictionary (models,
  libraries, companies, techniques...). `intelligence/entities/tagger.py` links
  documents to entities (`mentions`, with title/abstract as evidence) using the
  existing `entities` and `document_entities` tables. `/api/trends` compares
  distinct documents in the last N days with the N days before. Early on the
  comparison is skewed because the database only holds what was ingested so far.
- **Weekly digest**: `jobs/reports/weekly_digest.py`, written by the daily job on
  Sunday (or Monday if missed) to `storage/digests/weekly/YYYY-Www.md`. It uses
  the relevance score, existing AI summaries and trends; it calls no model.
- **Alerts**: `config/alerts.toml` (keywords and author names) matched against
  recent documents on every request to `/api/alerts`; there is no stored state.
- **Library summaries**: the digest step also summarizes saved (non-discarded)
  documents that have none, in the same Ollama session.
- **Relevance in "Preguntar"**: the best fused BM25+vector candidates are
  re-ranked with 75 % match / 25 % relevance score.
- Daily job order now: backup, arXiv, GitHub, Hugging Face, feeds, Hacker News,
  entities, embeddings, digest (+library summaries), weekly digest.
  GitHub's unauthenticated limit is 60 requests/hour: running the job many times
  in one hour ends `partial`; one run per day is fine.

### Not built yet

Full-text retrieval of papers, authentication, and the final step (cloud
database and an app/web); see `docs/ROADMAP.md`.
