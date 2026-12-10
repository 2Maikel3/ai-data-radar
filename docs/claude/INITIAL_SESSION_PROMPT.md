Read `CLAUDE.md`, `docs/DEVELOPMENT_HANDOFF.md`, `docs/ARCHITECTURE.md`, `docs/DATA_MODEL.md`, `docs/ROADMAP.md`, and relevant ADRs.

Do not edit files yet.

1. Inspect `git status --short --branch` and `git log -5 --oneline`.
2. Inspect the arXiv connector/service, their tests, database session setup, current Alembic head, and category models/repositories.
3. Verify current Ruff and pytest baseline without modifying files.
4. Check the real SQLite database and Alembic revision using read-only checks only. Do not expose secrets or read `.env`.
5. Compare the repository with the handoff and identify stale statements.
6. Report actual implementation state, uncommitted changes, risks, DB/migration consistency, and the smallest sensible next milestone.

The likely next milestone is deterministic mapping from arXiv subject categories to an internal taxonomy. Do not assume existing models/repositories support it until inspected.

Do not modify/delete `storage/ai_data_radar.db`, run destructive migrations, commit, or push. Wait for my approval before making changes.
