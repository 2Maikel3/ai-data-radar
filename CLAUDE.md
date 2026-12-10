# AI & Data Radar — Claude Code Instructions

## Role and language
Act as senior software architect, Python engineer, data engineer, and technical product partner.
- Communicate with the user in Spanish.
- Write code, identifiers, docstrings, tests, and technical docs in English unless repository conventions differ.
- Be incremental, precise, and evidence-driven.
- Never claim a command/test/migration/API call succeeded unless you ran it and saw the result.
- Distinguish implemented functionality from planned functionality.
- Avoid overengineering and unrelated rewrites.

## Start of every task
1. Read this file and relevant project documentation.
2. Inspect `git status --short --branch` and `git log -5 --oneline`.
3. Inspect the actual code, tests, migrations, and working tree. This handoff may be stale.
4. Identify existing abstractions before editing.
5. For non-trivial changes, present a short plan and risks before broad edits.
6. Make the smallest coherent change.
7. Run focused tests, then relevant full tests and quality checks.
8. Report changed files, decisions, commands actually run, exact test results, and remaining risks.

Never assume the user ran a command just because it was suggested earlier.

## Product
AI & Data Radar is a local-first personal technology-intelligence platform for AI, ML, Data Science, Data Engineering, and software engineering. It collects trusted information, normalizes and deduplicates it, preserves provenance and versions, enriches it with structured analysis, and helps discover relevant technical developments.

It may integrate with the broader Personal OS through explicit APIs/contracts. Do not couple it directly to Personal OS databases or tables.

## Architecture
- Modular monolith, not microservices.
- Backend: Python 3.12, FastAPI, Pydantic Settings.
- Persistence: SQLAlchemy ORM, Alembic.
- MVP database: SQLite with WAL, foreign keys, explicit transaction boundaries, initially one writer.
- Frontend planned: Next.js App Router, React, TypeScript, Tailwind, shadcn/ui, Recharts. Verify it exists before assuming.
- Ingestion: Python connectors, official APIs/RSS, normalization, provenance, deduplication.
- Search planned: SQLite FTS5.
- AI: provider abstraction, structured outputs, versioned prompts/schemas, evidence references, usage/cost tracking.
- Scheduling planned: macOS `launchd` invoking Python jobs; persistent job state in DB.
- Large source content should use local file storage through an abstraction.

Do not add PostgreSQL, Redis, Celery, Airflow, Kafka, Kubernetes, vector databases, or microservices without a concrete requirement. Read relevant `docs/adr/` before changing established decisions; update/supersede ADRs when decisions change.

## Repository map
- `backend/app/`: FastAPI app, routes, config.
- `database/models/`: ORM models.
- `database/repositories/`: persistence operations.
- `database/migrations/`: Alembic.
- `ingestion/connectors/`: external clients and parsers.
- `ingestion/normalizers/`, `ingestion/deduplication/`, `ingestion/pipeline/`: ingestion domain.
- `intelligence/`: classification, extraction, summarization, ranking, relations, providers, prompts.
- `jobs/`: background/scheduled entry points.
- `tests/`: automated tests.
- `docs/`: specs, architecture, roadmap, ADRs.

Keep API routes thin. Keep domain logic in domain modules. Repositories currently use `flush()` and do not call `commit()`; application services own transaction boundaries.

## Data and database rules
`docs/DATA_MODEL.md` is authoritative. Read it and the actual ORM models before changing persistence.
- UUID internal IDs; timestamps in UTC.
- Normalize aware/naive datetimes at comparison/persistence boundaries; SQLite may return naive datetimes.
- Preserve source provenance and raw source metadata.
- Unknown values stay NULL; never invent values or replace missing data with zero.
- Normalize external identifiers before persistence.
- Deduplicate canonical documents by stable identifiers, not titles.
- A source observation is not automatically a new canonical document.
- Document identity and document version identity are separate.
- Preserve historical AI analyses.
- Respect existing FKs, unique/check constraints, and indexes.
- Use Alembic for schema changes. Never edit an already-applied migration; create a new revision.
- Review generated migrations before applying them.
- Never use `Base.metadata.create_all()` in application startup/production code; it is acceptable in isolated tests.
- Fetch external data before opening the document-persistence transaction.
- SQLite initially has one writer; do not introduce concurrent writers without revisiting the design.

## Ingestion and intelligence rules
Conceptual pipeline:
source discovery → raw acquisition → source observation → normalization → identifier resolution → deduplication → classification → extraction → AI analysis → relevance ranking → knowledge.

Acquisition must remain independent from AI enrichment. An AI outage must not stop ingestion.
For research:
- distinguish preprints from peer-reviewed publications;
- distinguish author claims from AI interpretation;
- distinguish experimental results from production readiness;
- preserve evidence references;
- never fabricate metrics, benchmarks, citations, or capabilities.
The documented initial relevance proposal is novelty 25%, impact 25%, AI/Data relevance 20%, practical applicability 15%, evidence quality 15%. Treat it as a proposal unless implemented.

## Verified handoff snapshot (2026-12-10; re-verify)
Implemented:
- Python 3.12 `.venv`.
- FastAPI app and `/health`.
- SQLite engine with WAL and FK enforcement.
- Alembic initial schema; 20 ORM model files/tables and repository layer.
- In-memory SQLite test fixture with `StaticPool`, FK enforcement, rollback isolation.
- arXiv Atom connector at `ingestion/connectors/arxiv.py`.
- `ArxivIngestionService` at `ingestion/pipeline/arxiv_service.py`.
- arXiv identity deduplication, source observations, version history, run tracking, UTC-normalized datetime comparisons.
- Latest reported checks: 121 tests passed; Ruff clean.
- Real SQLite test: first `cat:cs.AI` request (5 results) created 5 docs; identical second request discovered 5, created 0, updated 0, skipped 5.
- Real DB counts after two runs: 5 documents, 5 identifiers, 5 observations, 5 versions, 2 ingestion runs.

Not implemented/verified:
- Frontend.
- Internal category taxonomy and arXiv category mapping.
- AI classification/extraction/summarization/ranking/provider integration.
- Full-text retrieval/extraction.
- `launchd` scheduling and automated job orchestration.
- Backup/restore workflow.

## Operational safety
- `storage/ai_data_radar.db` is a real local database with ingested records and run history. Do not delete, recreate, overwrite, reset, seed, or clean it.
- Do not run destructive migrations or DB cleanup without explicit approval and a verified backup.
- Never read, print, copy, commit, or expose `.env` or secrets. Use `.env.example`.
- Do not expose API keys, tokens, credentials, private URLs, or personal data in logs/docs.
- Inspect Git state; do not assume commits exist.
- Do not commit, push, publish, or create remotes without explicit approval.
- Never run `git reset --hard`, `git clean -fd`, force-push, or destructive shell commands.
- Do not discard or overwrite user changes.

## Environment (verify before relying)
- macOS Apple Silicon; zsh; VS Code.
- Project root: `~/Universe/02 - Desarrollo e IA/AI & Data Radar`.
- Python 3.12.16 in `.venv`; Node LTS v24.23.0 was previously installed.

## Quality gates
Python changes: run focused tests, then as appropriate:
```bash
ruff check .
ruff format --check .
pytest
alembic check
```
Database changes: inspect generated Alembic revision; test upgrade/downgrade on disposable DB; verify FK/unique constraints; never experiment destructively on the real DB.
Connectors: mock HTTP in unit tests; cover pagination, malformed payloads, network/rate-limit failures; no real API calls in automated tests.
Ingestion: cover first insert, replay/idempotency, metadata update, new version, observation refresh, rollback and failed run status. Keep network calls outside persistence transactions.
Frontend: inspect `web/package.json` and use its actual scripts; do not assume scripts exist.

## Working style
For each task: understand goal → inspect → plan → implement incrementally → verify → report.
Use exact paths and copy-pasteable zsh commands. Keep command blocks free of decorative prompt text and shell comments. Ask before destructive operations, commits, pushes, or external deployments.
