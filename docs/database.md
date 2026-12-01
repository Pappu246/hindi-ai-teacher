# Supabase database

Run `supabase/migrations/0001_initial_schema.sql` in the Supabase SQL Editor. It creates `user_profiles`, `generation_jobs`, and `source_citations`, indexes common lookups, and enables row-level security. Job and profile access is scoped to `auth.uid()`; citation reads are scoped through the parent job.

Create a private Storage bucket named `generated-media`. Storage object policies are intentionally deferred until the object path convention is finalized. Never expose the service-role key to the browser. Test RLS using two distinct authenticated users before production.
