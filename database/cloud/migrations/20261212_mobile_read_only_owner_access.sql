-- Supabase migration "mobile_read_only_owner_access" (already applied; copied
-- here for the record). One owner: the auth user whose id is in app_owner.
CREATE TABLE app_owner (user_id uuid PRIMARY KEY REFERENCES auth.users (id) ON DELETE CASCADE);
ALTER TABLE app_owner ENABLE ROW LEVEL SECURITY;
CREATE POLICY owner_sees_self ON app_owner FOR SELECT TO authenticated USING (user_id = (SELECT auth.uid()));

CREATE POLICY owner_read ON documents FOR SELECT TO authenticated USING (EXISTS (SELECT 1 FROM app_owner WHERE user_id = (SELECT auth.uid())));
CREATE POLICY owner_read ON user_library FOR SELECT TO authenticated USING (EXISTS (SELECT 1 FROM app_owner WHERE user_id = (SELECT auth.uid())));
CREATE POLICY owner_read ON entities FOR SELECT TO authenticated USING (EXISTS (SELECT 1 FROM app_owner WHERE user_id = (SELECT auth.uid())));
CREATE POLICY owner_read ON document_entities FOR SELECT TO authenticated USING (EXISTS (SELECT 1 FROM app_owner WHERE user_id = (SELECT auth.uid())));
CREATE POLICY owner_read ON ai_analyses FOR SELECT TO authenticated USING (EXISTS (SELECT 1 FROM app_owner WHERE user_id = (SELECT auth.uid())));
CREATE POLICY owner_read ON notes FOR SELECT TO authenticated USING (EXISTS (SELECT 1 FROM app_owner WHERE user_id = (SELECT auth.uid())));
