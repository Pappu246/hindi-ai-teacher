-- Apply only after review in a staging database. No production migration is automatic.
alter table public.generation_jobs drop constraint generation_jobs_status_check;
alter table public.generation_jobs add constraint generation_jobs_status_check check (status in
 ('queued','planning','researching','drafting','verifying','tts','rendering','validating','completed','needs_review','retrying','failed','cancelled'));
alter table public.generation_jobs
 add column progress jsonb not null default '{}'::jsonb,
 add column topic_plan jsonb,
 add column coverage_report jsonb,
 add column duration_seconds double precision check (duration_seconds > 0),
 add column subtitles_vtt_path text,
 add column cancel_requested boolean not null default false;

create table public.pipeline_checkpoints (
 generation_job_id uuid not null references public.generation_jobs(id) on delete cascade,
 checkpoint_key text not null,
 result jsonb not null,
 created_at timestamptz not null default now(),
 primary key (generation_job_id, checkpoint_key)
);
alter table public.pipeline_checkpoints enable row level security;
-- Checkpoints contain research/provider data; server-side DB role only, not browser clients.
revoke all on public.pipeline_checkpoints from anon, authenticated;
-- Do not let a browser mark its own job complete or modify verified artifacts.
revoke insert, update, delete on public.generation_jobs from anon, authenticated;
comment on column public.generation_jobs.duration_seconds is 'Measured final duration, never a target or cap';
drop policy "Users can update own jobs" on public.generation_jobs;
drop policy "Users can create own jobs" on public.generation_jobs;
