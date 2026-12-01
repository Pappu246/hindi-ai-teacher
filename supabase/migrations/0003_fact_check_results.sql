create table if not exists public.fact_check_results (
    id uuid primary key default gen_random_uuid(),
    generation_job_id uuid not null unique references public.generation_jobs(id) on delete cascade,
    status text not null check (status in ('passed', 'passed_with_removals', 'needs_review')),
    report jsonb not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists idx_fact_check_results_status
    on public.fact_check_results (status, updated_at desc);

alter table public.fact_check_results enable row level security;

create policy "Users can read own fact check results"
    on public.fact_check_results for select to authenticated
    using (
        exists (
            select 1 from public.generation_jobs j
            where j.id = generation_job_id and j.user_id = auth.uid()
        )
    );

comment on table public.fact_check_results is
    'Claim-level fact-check report and filtered script for each generation job.';
