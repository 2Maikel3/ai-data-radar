# AI & Data Radar

**Live demo / Demo en vivo:** [ai-data-radar-public-2-maikel3.vercel.app](https://ai-data-radar-public-2-maikel3.vercel.app)
(public, read-only: latest items, trends and weekly digest / pública y de solo lectura:
lo último, tendencias y resumen semanal). There is also a private mobile app
(`mobile/`, login required) and the full local panel (`web/`) / También hay una app móvil
privada (`mobile/`, con login) y el panel local completo (`web/`).

**EN** — A local-first personal radar for AI, machine learning, data science and data
engineering news. It collects from trusted sources, deduplicates, ranks by relevance,
answers questions over what it collected (RAG) and mirrors the data to the cloud for
read-only access from a phone or the public web. Everything AI runs locally and free
(Ollama), with no API costs.

**ES** — Radar personal *local-first* de novedades en IA, ML, ciencia de datos e ingeniería
de datos. Recoge fuentes fiables, elimina duplicados, ordena por relevancia, responde
preguntas sobre lo recogido (RAG) y replica los datos en la nube para consultarlos en
solo lectura desde el móvil o la web pública. La IA corre en local y gratis (Ollama).

<!-- Screenshots: add docs/images/panel.png, mobile.png and reference them here. -->

## What it does

- **Ingestion** from arXiv, GitHub releases, Hugging Face, 30+ blogs/newsletters (RSS/Atom)
  and Hacker News. Provenance and versions are kept; duplicates are merged by stable
  identifiers or title, never silently dropped.
- **Full text** of articles (robots.txt-aware) and **local AI summaries** (Ollama,
  `qwen3:4b`), always labelled as AI interpretation.
- **Relevance ranking** (novelty, impact, AI/data fit, applicability, evidence, personal
  interest learnt from what you save or discard, by topic and by entity).
- **Hybrid search + RAG**: SQLite FTS5 (BM25) plus local embeddings, merged with reciprocal
  rank fusion; answers cite their sources. A fixed evaluation set lives in `docs/evals/`.
- **Entities, trends, alerts, daily and weekly digests**, email alerts (Resend or SMTP).
- **Source health checks**: flags feeds that fail, stay empty or go silent.
- **Cloud mirror** (Supabase Postgres + pgvector, row-level security) and a private
  read-only mobile app (`mobile/`) and public read-only site (`public-web/`).
- **Desktop app** (Electron shell in `desktop/`) that starts the local stack.

## Architecture

Modular monolith, deliberately simple (see `docs/ARCHITECTURE.md` and `docs/adr/`).

| Layer | Technology |
|---|---|
| API | Python 3.12, FastAPI, Pydantic Settings |
| Persistence | SQLAlchemy 2, Alembic, SQLite (WAL, FTS5) |
| Ingestion | Python connectors, normalizers, dedup, daily job (launchd) |
| AI | Ollama (local), provider abstraction, versioned prompts, evidence references |
| Panel | Next.js (App Router), React, TypeScript, Tailwind |
| Cloud | Supabase (Postgres, pgvector, RLS), Vercel |
| Desktop | Electron |

The local SQLite database is the master; a daily job pushes only new data one-way to
Supabase. The data model is documented in `docs/DATA_MODEL.md`.

## Run it locally

Requirements: Python 3.12, Node 20+, optionally [Ollama](https://ollama.com).

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # all keys are optional
alembic upgrade head
python -m jobs.ingestion.daily  # collect data (add --help for options)
scripts/run_radar.sh            # API on :8000, panel on :3000
```

Tests and checks:

```bash
pytest && ruff check . && ruff format --check .
```

## Configuration

Sources and behaviour live in `config/` (`feeds.toml`, `entities.toml`, `alerts.toml`).
Secrets go only in `.env` (git-ignored); `.env.example` lists every option. Cloud sync,
email alerts and the GitHub token are opt-in.

## Notes

Built incrementally with an AI pair programmer; design decisions are recorded in
`docs/adr/`. Content collected from third-party sources stays in the local database and is
not part of this repository.

## License

MIT, see [LICENSE](LICENSE).
