create extension if not exists pgcrypto;

create table if not exists public.user_profiles (id uuid primary key references auth.users(id) on delete cascade, display_name text, education_level text, created_at timestamptz not null default now(), updated_at timestamptz not null default now());
create table if not exists public.generation_jobs (
 id uuid primary key default gen_random_uuid(), user_id uuid not null references auth.users(id) on delete cascade,
 topic text not null check (char_length(topic) between 2 and 240), education_level text not null,
 language_mode text not null default 'hi-en', status text not null default 'queued' check (status in ('queued','researching','drafting','verifying','rendering','completed','failed')),
 script jsonb, notes text, revision_questions jsonb not null default '[]'::jsonb, video_path text, subtitles_path text, pdf_notes_path text, error_message text,
 created_at timestamptz not null default now(), updated_at timestamptz not null default now());
create table if not exists public.source_citations (
 id uuid primary key default gen_random_uuid(), generation_job_id uuid not null references public.generation_jobs(id) on delete cascade,
 claim_text text not null, source_title text not null, source_url text not null, publisher text, accessed_at timestamptz not null default now(),
 verification_status text not null default 'pending' check (verification_status in ('pending','supported','contradicted','insufficient')));
create index if not exists idx_generation_jobs_user_created on public.generation_jobs(user_id, created_at desc);
create index if not exists idx_generation_jobs_status on public.generation_jobs(status);
create index if not exists idx_source_citations_job on public.source_citations(generation_job_id);
alter table public.user_profiles enable row level security;
alter table public.generation_jobs enable row level security;
alter table public.source_citations enable row level security;
create policy "Users can read own profile" on public.user_profiles for select to authenticated using (auth.uid() = id);
create policy "Users can insert own profile" on public.user_profiles for insert to authenticated with check (auth.uid() = id);
create policy "Users can update own profile" on public.user_profiles for update to authenticated using (auth.uid() = id) with check (auth.uid() = id);
create policy "Users can read own jobs" on public.generation_jobs for select to authenticated using (auth.uid() = user_id);
create policy "Users can create own jobs" on public.generation_jobs for insert to authenticated with check (auth.uid() = user_id);
create policy "Users can update own jobs" on public.generation_jobs for update to authenticated using (auth.uid() = user_id) with check (auth.uid() = user_id);
create policy "Users can read own citations" on public.source_citations for select to authenticated using (exists (select 1 from public.generation_jobs j where j.id = generation_job_id and j.user_id = auth.uid()));
-- Create a private 'generated-media' Storage bucket in the dashboard. Add object policies after finalizing the object path convention.
