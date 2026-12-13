-- Supabase migration "public_read_only_tables": data for the open web (public-web/).
-- Only these three tables are readable by the anonymous role. The real tables
-- (documents, user_library, notes, ...) keep no policy for anon.
-- Filled by jobs/sync/public_extras.py; contains nothing personal and no full texts.

CREATE TABLE public_documents (
  id uuid PRIMARY KEY,
  title text NOT NULL,
  url text,
  content_type varchar(16) NOT NULL,
  published_at timestamptz,
  discovered_at timestamptz NOT NULL,
  moment timestamptz NOT NULL,
  excerpt text,
  ai_summary text,
  categories jsonb NOT NULL DEFAULT '[]'
);
CREATE INDEX ix_public_documents_moment ON public_documents (moment DESC);
CREATE INDEX ix_public_documents_type_moment ON public_documents (content_type, moment DESC);

CREATE TABLE public_trends (
  period_days integer NOT NULL,
  rank integer NOT NULL,
  name text NOT NULL,
  entity_type varchar(32) NOT NULL,
  current_count integer NOT NULL,
  previous_count integer NOT NULL,
  examples jsonb NOT NULL DEFAULT '[]',
  PRIMARY KEY (period_days, rank)
);

CREATE TABLE public_digests (
  name varchar(16) PRIMARY KEY,
  markdown text NOT NULL,
  updated_at timestamptz NOT NULL
);

ALTER TABLE public_documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE public_trends ENABLE ROW LEVEL SECURITY;
ALTER TABLE public_digests ENABLE ROW LEVEL SECURITY;

CREATE POLICY public_read ON public_documents FOR SELECT TO anon, authenticated USING (true);
CREATE POLICY public_read ON public_trends FOR SELECT TO anon, authenticated USING (true);
CREATE POLICY public_read ON public_digests FOR SELECT TO anon, authenticated USING (true);

-- Read-only through the API, whatever the default grants were.
REVOKE ALL ON public_documents, public_trends, public_digests FROM anon, authenticated;
GRANT SELECT ON public_documents, public_trends, public_digests TO anon, authenticated;
