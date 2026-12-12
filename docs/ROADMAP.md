# Development Roadmap

## Hito 0 - Foundation & Architecture

- [x] Create repository.
- [x] Create initial directory structure.
- [x] Configure Python virtual environment.
- [x] Configure Git ignore rules.
- [ ] Complete technical documentation.
- [ ] Define initial dependency management.
- [ ] Configure backend foundation.
- [ ] Configure frontend foundation.
- [ ] Configure database and migrations.
- [ ] Implement health check.
- [ ] Validate local execution.

Acceptance:
Frontend and backend run independently and communicate
through a documented API.

## Hito 1 - Data Acquisition

- Design connector interface.
- Implement arXiv connector.
- Implement GitHub Releases connector.
- Implement Hugging Face connector.
- Normalize source records.
- Implement identifier resolution.
- Implement deduplication.
- Persist ingestion history.

Acceptance:
Repeated ingestion does not create duplicate canonical
documents and source provenance is preserved.

## Hito 2 - Intelligence Engine

- Define technology taxonomy.
- Define analysis schemas.
- Implement provider abstraction.
- Implement classification.
- Implement structured extraction.
- Implement summarization.
- Implement relevance scoring.
- Track prompts, tokens and costs.

Acceptance:
Analyses are structured, versioned and traceable.

## Hito 3 - Radar Dashboard

- Main dashboard.
- Research Radar.
- Model Radar.
- Production Radar.
- Search.
- Filters.
- Saved items.

Acceptance:
Users can browse and filter real ingested information.

## Hito 4 - Knowledge System

- Personal library.
- Reading states.
- Notes.
- Tags.
- Document relationships.
- Learning paths.

Acceptance:
Knowledge can be saved, organized and retrieved.

## Hito 5 - Technical Assistant

- Conversational interface.
- Contextual retrieval.
- RAG.
- Paper explanations.
- Technology comparisons.
- External research.

Acceptance:
Answers provide traceable evidence and distinguish
stored information from external information.

## Hito 6 - Automation & Ecosystem

- launchd scheduling.
- Daily reports.
- Weekly reports.
- macOS notifications.
- PWA.
- Secure remote access.
- Personal OS integration.

Acceptance:
Scheduled processing operates reliably and the application
can be accessed through an authorized remote setup.

## Development rules

- Do not skip acceptance criteria.
- Add tests for important business logic.
- Update documentation when architecture changes.
- Record significant architectural decisions.
- Never assume an unexecuted command succeeded.

## Final step (requested 2026-12-12, do NOT start before everything else is done and the user confirms)

Take the radar beyond the local machine:

- Upload the data to a cloud database: Supabase (Postgres with pgvector for the embeddings), after a verified backup and a migration plan from SQLite.
- Ship it as a desktop app to run locally, or as a deployed web (Vercel).
- Pending decisions then: pgvector schema, where the daily job runs, and how the local Ollama models are used (or not) once deployed.
