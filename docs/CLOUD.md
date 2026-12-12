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

# Desktop app

`desktop/` is an Electron shell: it starts the local API (:8000) and panel (:3000)
if they are not already running, shows the panel in a window and stops only what
it started when you quit. Ollama is still started on demand by the API.

```bash
cd desktop && npm install && npm run pack
```

This builds `desktop/dist/AI & Data Radar-darwin-arm64/AI & Data Radar.app`; drag it
to Applications. It remembers the project folder it was built from. The panel
must be built once (`cd web && npm run build`). The app is not code-signed: the
first time, right-click it and choose Open.

# Email alerts (Resend)

The daily job emails new matches of `config/alerts.toml`, once each.

1. Sign up at resend.com with the email where you want to receive the alerts.
2. API Keys > Create API key (permission: sending). Copy it once.
3. In `.env` (never in chat or git):

   ```
   ALERT_EMAIL_TO=the_email_you_signed_up_with
   RESEND_API_KEY=re_...
   ```

Without a verified domain Resend only delivers to the signup email, sent from
`onboarding@resend.dev`. SMTP (`SMTP_*` in `.env.example`) still works instead.
