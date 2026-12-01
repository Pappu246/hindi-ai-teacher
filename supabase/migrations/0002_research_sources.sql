create table if not exists public.research_sources (
    id uuid primary key default gen_random_uuid(),
    generation_job_id uuid not null references public.generation_jobs(id) on delete cascade,
    source_title text not null,
    source_url text not null,
    publisher text not null,
    extracted_content text not null,
    search_query text not null,
    provider text not null check (provider in ('tavily', 'serper')),
    relevance_score double precision not null default 0 check (relevance_score between 0 and 1),
    trust_score double precision not null default 0 check (trust_score between 0 and 1),
    retrieved_at timestamptz not null default now(),
    created_at timestamptz not null default now(),
    unique (generation_job_id, source_url)
);

create index if not exists idx_research_sources_job_rank
    on public.research_sources (generation_job_id, trust_score desc, relevance_score desc);

alter table public.research_sources enable row level security;

create policy "Users can read own research sources"
    on public.research_sources for select to authenticated
    using (
        exists (
            select 1 from public.generation_jobs j
            where j.id = generation_job_id and j.user_id = auth.uid()
        )
    );

comment on table public.research_sources is
    'Retrieved research evidence. Claim-level citations are added later by the verification stage.';
