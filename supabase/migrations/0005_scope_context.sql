-- Apply to staging only after reviewing migration sequence and owner-write model.
alter table public.generation_jobs add column scope_context jsonb not null default '{"mode":"open_topic"}'::jsonb;
alter table public.generation_jobs add constraint generation_jobs_scope_context_object check (jsonb_typeof(scope_context) = 'object');
comment on column public.generation_jobs.scope_context is 'Validated topic-scope context; syllabus text is untrusted context, not factual evidence.';
