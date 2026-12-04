-- Hindi AI Teacher — core schema migration (idempotent, forward-only).
-- Mirrors every SQL statement in the backend (asyncpg raw SQL):
--   app/services/quotas.py        generation_jobs insert + advisory-lock quota checks
--   app/tasks/pipeline.py         checkpoints upsert, progress/complete/status updates,
--                                 queued_jobs scan, retention sweep
--   app/api/routes/topics.py      _owned_topic select, cancel, retry (checkpoint delete)
--   app/services/deletion.py      ownership-scoped deletes
--   app/services/fact_checking.py fact_check_results upsert
--   app/services/research.py      research_sources upsert
-- All DDL is CREATE ... IF NOT EXISTS so the migration is safely re-runnable.

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

CREATE TABLE IF NOT EXISTS public.generation_jobs (
    id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id               text NOT NULL,
    topic                 text NOT NULL,
    education_level       text NOT NULL,
    language_mode         text NOT NULL DEFAULT 'hi-en',
    scope_context         jsonb NOT NULL DEFAULT '{}'::jsonb,
    status                text NOT NULL DEFAULT 'queued',
    cancel_requested      boolean NOT NULL DEFAULT false,
    error_message         text,
    topic_plan            jsonb,
    progress              jsonb NOT NULL DEFAULT '{}'::jsonb,
    script                jsonb,
    coverage_report       jsonb,
    notes                 text,
    revision_questions    jsonb,
    video_path            text,
    subtitles_path        text,
    subtitles_vtt_path    text,
    pdf_notes_path        text,
    duration_seconds      double precision,
    created_at            timestamptz NOT NULL DEFAULT now(),
    updated_at            timestamptz NOT NULL DEFAULT now()
);

-- Quota counting scans (quotas.py): status filter + created_at window.
CREATE INDEX IF NOT EXISTS generation_jobs_user_status_idx
    ON public.generation_jobs (user_id, status);
CREATE INDEX IF NOT EXISTS generation_jobs_user_created_idx
    ON public.generation_jobs (user_id, created_at);

-- Queue scan / retention (tasks/pipeline.py).
CREATE INDEX IF NOT EXISTS generation_jobs_status_updated_idx
    ON public.generation_jobs (status, updated_at);

-- Idempotent status transitions: one row per job.
CREATE TABLE IF NOT EXISTS public.pipeline_checkpoints (
    generation_job_id uuid NOT NULL REFERENCES public.generation_jobs (id) ON DELETE CASCADE,
    checkpoint_key    text NOT NULL,
    result            jsonb NOT NULL,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (generation_job_id, checkpoint_key)
);

-- One fact-check report per job; upsert keyed on generation_job_id.
CREATE TABLE IF NOT EXISTS public.fact_check_results (
    generation_job_id uuid PRIMARY KEY REFERENCES public.generation_jobs (id) ON DELETE CASCADE,
    status            text NOT NULL,
    report            jsonb NOT NULL,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now()
);

-- Research evidence per job; upsert keyed on (generation_job_id, source_url).
CREATE TABLE IF NOT EXISTS public.research_sources (
    generation_job_id  uuid NOT NULL REFERENCES public.generation_jobs (id) ON DELETE CASCADE,
    source_url         text NOT NULL,
    source_title       text NOT NULL,
    publisher          text NOT NULL,
    extracted_content  text,
    search_query       text,
    provider           text,
    relevance_score    double precision NOT NULL DEFAULT 0,
    trust_score        double precision NOT NULL DEFAULT 0,
    retrieved_at       text,
    created_at         timestamptz NOT NULL DEFAULT now(),
    updated_at         timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (generation_job_id, source_url)
);

-- _owned_topic / cancel / retry: freshness of updated_at drives stale-job reclaim.
-- DROP + CREATE (not CREATE ... IF NOT EXISTS) so the function definition is
-- replaced cleanly on every apply; the endpoint used for live verification
-- rejects IF NOT EXISTS on CREATE FUNCTION.
DROP FUNCTION IF EXISTS public.touch_job_updated_at();
CREATE FUNCTION public.touch_job_updated_at()
RETURNS trigger AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Deterministic updated_at on any direct row write (belt-and-braces for the
-- explicit updated_at=now() calls in the app; keeps freshness index honest).
DROP TRIGGER IF EXISTS generation_jobs_touch_updated_at ON public.generation_jobs;
CREATE TRIGGER generation_jobs_touch_updated_at
    BEFORE UPDATE ON public.generation_jobs
    FOR EACH ROW EXECUTE FUNCTION public.touch_job_updated_at();

DROP TRIGGER IF EXISTS pipeline_checkpoints_touch_updated_at ON public.pipeline_checkpoints;
CREATE TRIGGER pipeline_checkpoints_touch_updated_at
    BEFORE UPDATE ON public.pipeline_checkpoints
    FOR EACH ROW EXECUTE FUNCTION public.touch_job_updated_at();

DROP TRIGGER IF EXISTS fact_check_results_touch_updated_at ON public.fact_check_results;
CREATE TRIGGER fact_check_results_touch_updated_at
    BEFORE UPDATE ON public.fact_check_results
    FOR EACH ROW EXECUTE FUNCTION public.touch_job_updated_at();

DROP TRIGGER IF EXISTS research_sources_touch_updated_at ON public.research_sources;
CREATE TRIGGER research_sources_touch_updated_at
    BEFORE UPDATE ON public.research_sources
    FOR EACH ROW EXECUTE FUNCTION public.touch_job_updated_at();
