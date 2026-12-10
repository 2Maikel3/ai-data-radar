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
