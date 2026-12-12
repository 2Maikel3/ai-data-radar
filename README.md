# AI & Data Radar

Personal Technology Intelligence Hub.

AI & Data Radar is a local-first platform designed to discover,
monitor, understand and organize relevant developments in:

- Artificial Intelligence
- Machine Learning
- Data Science
- Data Engineering
- Software Engineering

## Core capabilities

- Automated ingestion from reliable sources.
- Research papers, models and technology monitoring.
- Normalization and deduplication.
- AI-powered technical analysis.
- Relevance ranking and trend detection.
- Personal technical knowledge base.
- Technical conversational assistant.
- Daily and weekly intelligence reports.

## Architecture

- Frontend: Next.js, React and TypeScript.
- Backend: Python and FastAPI.
- Database: SQLite for the MVP.
- ORM: SQLAlchemy.
- Migrations: Alembic.
- Search: SQLite FTS5.
- Scheduling: macOS launchd.
- AI: Provider-independent LLM integration.

## Project structure

- web/: frontend application.
- backend/: API application.
- ingestion/: source connectors and data pipelines.
- intelligence/: AI processing and analysis.
- database/: persistence and repositories.
- jobs/: scheduled and background jobs.
- config/: application configuration.
- storage/: local application data.
- tests/: automated tests.
- docs/: technical documentation.

## Development status

Implemented (local, SQLite):

- arXiv, GitHub Releases (watch list in `config/watchlist.toml`) and Hugging Face trending-models ingestion, with provenance and idempotent replay.
- Rule-based classification into the internal taxonomy (no AI).
- Daily entry point: `python -m jobs.ingestion.daily`. To schedule it with launchd: `scripts/launchd/install_daily_ingestion.sh [HOUR] [MINUTE]`.

- Daily digest (`storage/digests/`) summarized by a local Ollama model (`qwen3:4b` by default, chosen by measurement: see `docs/benchmarks/`; change it with `SUMMARY_MODEL` in `.env`), started on demand and stopped afterwards. Works without AI.
- Read-only API (`/api/documents`, `/api/categories`, `/api/stats`, `/api/digest/latest`) and a local web panel (Next.js, `web/`). Start both with `scripts/run_radar.sh` and open http://localhost:3000.

Not implemented yet: full-text search (FTS5), personal library and notes, relevance ranking, backups.
