import { redirect } from "next/navigation";

import { isOwner } from "@/lib/radar";
import { createClient } from "@/lib/supabase/server";

/** The signed-in owner's client, or a redirect to /login. */
export async function ownerClient() {
  const supabase = await createClient();
  const { data } = await supabase.auth.getClaims();
  const userId = data?.claims?.sub;
  if (!userId) redirect("/login");
  const owner = await isOwner(supabase, userId);
  return { supabase, owner, email: (data?.claims?.email as string | undefined) ?? null };
}
