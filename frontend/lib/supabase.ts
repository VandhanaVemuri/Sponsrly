import { createClient, type SupabaseClient } from "@supabase/supabase-js";

const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
const anon = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

// null until you add your Supabase keys to .env.local; the app then runs in "local mode"
export const supabase: SupabaseClient | null = url && anon ? createClient(url, anon) : null;
