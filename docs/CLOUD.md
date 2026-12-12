# Cloud copy (Supabase)

The local SQLite database is the master. A Supabase project (`ai-data-radar`,
free plan, eu-west-1) holds a one-way mirror: documents, summaries, entities,
library, notes and the vectors as pgvector `vector(1024)`.

- Schema: `database/cloud/schema.py` generates the DDL from the ORM models; it was
  applied to the project as the migration `radar_initial_schema`.
- Security: row-level security is enabled on every table with **no policies**, so
  the public API keys can read nothing. Only the database owner (the connection
  string below) can read or write. Do not add policies without a reason.
- Sync: `python -m jobs.sync.supabase_sync`, also the last step of the daily job.
  It sends only what is new or changed and never deletes anything in the cloud.

## Enable the sync (once)

1. In the Supabase dashboard open the project, press **Connect** and copy the
   **Session pooler** URI. Put your database password in it.
2. Add it to `.env` (never commit or paste it anywhere):

   ```
   SUPABASE_DB_URL=postgresql://postgres.<ref>:<password>@aws-0-eu-west-1.pooler.supabase.com:5432/postgres
   ```

3. Run `python -m jobs.sync.supabase_sync`. The first run uploads everything
   (about 20 MB plus vectors); later runs are incremental.

Free projects pause after a week without activity; the daily sync keeps it awake.
