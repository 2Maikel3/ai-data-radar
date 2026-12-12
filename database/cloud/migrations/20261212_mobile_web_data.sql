-- Supabase migration "mobile_web_data": what the mobile web (mobile/) reads.
-- Applied to the cloud project after "mobile_read_only_owner_access", which
-- created app_owner and owner_read policies on documents, user_library,
-- entities, document_entities, ai_analyses and notes.
--
-- Everything here is read-only for one signed-in owner (a row in app_owner).
-- The anon key still reads nothing.

-- Category names on the cards.
CREATE POLICY owner_read ON categories FOR SELECT TO authenticated
  USING (EXISTS (SELECT 1 FROM app_owner WHERE user_id = (SELECT auth.uid())));
CREATE POLICY owner_read ON document_categories FOR SELECT TO authenticated
  USING (EXISTS (SELECT 1 FROM app_owner WHERE user_id = (SELECT auth.uid())));

-- Cloud-only tables written by jobs/sync/cloud_extras.py.
CREATE TABLE cloud_digests (
  name varchar(32) PRIMARY KEY,
  kind varchar(8) NOT NULL CHECK (kind IN ('daily', 'weekly')),
  markdown text NOT NULL,
  updated_at timestamptz NOT NULL
);
CREATE TABLE cloud_alert_matches (
  alert_name varchar(200) NOT NULL,
  document_id uuid NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
  position integer NOT NULL,
  total integer NOT NULL,
  computed_at timestamptz NOT NULL,
  PRIMARY KEY (alert_name, document_id)
);
CREATE INDEX ix_cloud_alert_matches_document ON cloud_alert_matches (document_id);
ALTER TABLE cloud_digests ENABLE ROW LEVEL SECURITY;
ALTER TABLE cloud_alert_matches ENABLE ROW LEVEL SECURITY;
CREATE POLICY owner_read ON cloud_digests FOR SELECT TO authenticated
  USING (EXISTS (SELECT 1 FROM app_owner WHERE user_id = (SELECT auth.uid())));
CREATE POLICY owner_read ON cloud_alert_matches FOR SELECT TO authenticated
  USING (EXISTS (SELECT 1 FROM app_owner WHERE user_id = (SELECT auth.uid())));

-- Entity trends, same rule as backend/app/services/trends.py: distinct documents
-- mentioning each entity in the last `days` days vs the `days` before, at the
-- publication date (or discovery when undated). SECURITY INVOKER: RLS applies.
CREATE FUNCTION radar_trends(days integer DEFAULT 7, max_rows integer DEFAULT 30)
RETURNS TABLE (
  entity_id uuid,
  name text,
  entity_type text,
  current_count integer,
  previous_count integer,
  examples jsonb
)
LANGUAGE sql STABLE SECURITY INVOKER SET search_path = public
AS $$
  WITH mentions AS (
    SELECT de.entity_id, d.id, d.title, d.canonical_url,
           coalesce(d.published_at, d.discovered_at) AS moment
    FROM document_entities de
    JOIN documents d ON d.id = de.document_id
    WHERE coalesce(d.published_at, d.discovered_at) >= now() - make_interval(days => 2 * days)
      AND coalesce(d.published_at, d.discovered_at) <= now()
  ), counted AS (
    SELECT m.entity_id,
           count(DISTINCT m.id) FILTER (WHERE m.moment >= now() - make_interval(days => days))::int AS cur,
           count(DISTINCT m.id) FILTER (WHERE m.moment < now() - make_interval(days => days))::int AS prev
    FROM mentions m
    GROUP BY m.entity_id
  )
  SELECT e.id, e.name::text, e.entity_type::text, c.cur, c.prev,
         coalesce((
           SELECT jsonb_agg(jsonb_build_object('id', x.id, 'title', x.title, 'url', x.canonical_url))
           FROM (
             SELECT m.id, m.title, m.canonical_url
             FROM mentions m
             WHERE m.entity_id = c.entity_id AND m.moment >= now() - make_interval(days => days)
             ORDER BY m.moment DESC
             LIMIT 3
           ) x
         ), '[]'::jsonb)
  FROM counted c
  JOIN entities e ON e.id = c.entity_id
  WHERE c.cur > 0
  ORDER BY c.cur DESC, c.cur - c.prev DESC
  LIMIT max_rows
$$;
REVOKE EXECUTE ON FUNCTION radar_trends(integer, integer) FROM public, anon;
GRANT EXECUTE ON FUNCTION radar_trends(integer, integer) TO authenticated;
