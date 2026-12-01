# Architecture

The student submits one topic and education level in Next.js. FastAPI validates requests, authenticates the user, creates a generation job, and enqueues work in Redis/Celery. Workers perform trusted-source research, script generation, claim-level verification, scene planning, Hindi TTS, Remotion/FFmpeg assembly, quality review, and upload to private Supabase Storage.

```text
Next.js -> FastAPI -> Supabase Auth/PostgreSQL
                 -> Redis -> Celery worker
                    Research -> Script -> Fact-check -> Visuals -> TTS -> Render -> QA
Artifacts -> private Supabase Storage -> signed download URLs
```

PostgreSQL is the source of truth for job state; Redis is queue infrastructure. Every factual script claim must be supported by retrieved evidence. Contradicted or insufficient claims must be corrected or omitted. Keep provider credentials server-side, use idempotent jobs, bounded retries, caching, per-user quotas, and signed URLs.

Only the UI shell, API health endpoint, schema, and local infrastructure are implemented in this scaffold; pipeline integrations remain future work.
