# AI & Data Radar — Development Handoff

Snapshot: 2026-12-10. This is a handoff, not a substitute for inspecting the repository. Current code, tests, migrations, and DB state are authoritative.

## Verified milestone: arXiv ingestion
First real run:
- Query `cat:cs.AI`, max 5
- completed; discovered 5; created 5; updated 0; skipped 0

Second identical real run:
- completed; discovered 5; created 0; updated 0; skipped 5

Reported SQLite counts:
- documents: 5
- document_identifiers: 5
- document_sources: 5
- document_versions: 5
- ingestion_runs: 2

Real DB: `storage/ai_data_radar.db`. Do not reset or delete it.

## Latest reported quality baseline
- `pytest -v tests/ingestion`: 16 passed
- `pytest`: 121 passed
- Ruff checks on ingestion pipeline: all passed
Re-run before building on this state.

## Important files
- `ingestion/connectors/arxiv.py`
- `ingestion/pipeline/arxiv_service.py`
- `tests/ingestion/test_arxiv_connector.py`
- `tests/ingestion/test_arxiv_ingestion_service.py`
- `tests/conftest.py`
- `database/session.py`
- `database/repositories/`
- `docs/DATA_MODEL.md`
- `docs/ARCHITECTURE.md`
- `docs/ROADMAP.md`
- `docs/adr/`

## Architecture summary
Modular monolith; Python 3.12, FastAPI, SQLAlchemy, Alembic; SQLite WAL, FK enforcement, one writer initially. Ingestion must be independent of AI enrichment. macOS `launchd` is intended for scheduling but is not implemented/verified. Avoid microservices, Redis, Celery, Airflow, Kafka, Kubernetes, vector DBs, or PostgreSQL until justified.

## Likely next milestone: deterministic classification
Before coding:
1. Read `docs/DATA_MODEL.md`, architecture, roadmap, relevant ADRs.
2. Inspect `Category` and `DocumentCategory` models and repositories.
3. Inspect existing taxonomy/category conventions, if any.
4. Propose a small internal taxonomy and explicit arXiv subject-category mapping.
5. Implement idempotent persistence via `categories` and `document_categories`, preserving original arXiv categories in source metadata.
6. Test multiple categories, unknown categories, replay/idempotency, and reclassification.
7. Update docs/roadmap.

Do not assume category repositories/models support this until inspected. Do not introduce LLM classification in this milestone unless the user changes scope.

## First checks for a new session
- `git status --short --branch`
- `git log -5 --oneline`
- inspect current Alembic head and actual DB revision using read-only commands
- verify current files and rerun tests/Ruff
- check if frontend exists before making frontend assumptions

User preferences: communicate in Spanish; exact file paths and commands; inspect before editing; incremental changes; explain important trade-offs; no claims of success without execution; ask before destructive operations, DB resets, commits, pushes, or deployments.
