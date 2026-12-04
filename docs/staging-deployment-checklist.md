# Staging deployment checklist

> Prepares the staging deploy phase for the Hindi AI Teacher MVP. Grounded in the
> actual repo: `docker-compose.yml` (frontend, backend, worker, redis),
> `backend/Dockerfile`, `backend/VideoWorker.Dockerfile`, `frontend/Dockerfile`,
> `supabase/migrations`, `.github/workflows/e2e-tests.yml`, and `.env.example`.
> Session branch `arena/b5a2fe22-hindi-ai-teacher`, tip `6397078`. Date: 2026-12-03.

Run phases in order. Each step has a **check** to confirm before proceeding. Do not
treat a build success as a deploy success — verify runtime behavior.

## Phase 0 — Pre-deployment prerequisites

- [ ] **Supabase project** provisioned (Postgres, Auth, Storage) with a service-role
      key and anon key.
- [ ] **Storage bucket** `generated-media` created for video, subtitles (SRT + VTT),
      and PDF notes; CORS policy configured to allow the app origin for
      `crossOrigin="anonymous"` video/VTT loading (R09).
      (**Bucket provisioned 2026-12-04** on project `lyijeznstkfhmvvwdzig`, private
      — object-level CORS/signed-URL/upload-delete verification still needs the
      backend running or direct network access to the Supabase Storage endpoint.)
- [ ] **Redis** available for Celery broker + result backend.
- [ ] **Provider keys** available: `OPENAI_API_KEY` (content + fact-check),
      `SARVAM_API_KEY` (TTS), research key (`TAVILY_API_KEY` / `SERPER_API_KEY`).
- [ ] **Chromium** available to the renderer (`CHROME_BIN`) — no browser download.
- [ ] **Secrets** stored in the deployment secret manager, **not** in the repo.
      Confirm no hardcoded secrets (see `docs/security-audit-stage2.md`).
- [ ] **`.env`** populated from `.env.example` for staging; `APP_ENV=staging`.

## Phase 1 — Infrastructure & database

- [ ] Apply `supabase/migrations/001_create_core_schema.sql` to the staging database.
      (**DONE + live-verified 2026-12-04** on Supabase Postgres 17 project
      `lyijeznstkfhmvvwdzig` — commit `bac7395`. The schema, all app SQL paths,
      cascade delete, and status transitions were run against real Postgres.)
- [ ] Confirm the `generation_jobs` and `pipeline_checkpoints` tables exist with the
      `(generation_job_id, checkpoint_key)` primary key (checkpoint replacement
      relies on it; R08). **Verified live.**
- [ ] Confirm row-level security policy is appropriate — note the app uses the
      **service-role** connection (bypasses RLS) and enforces ownership in app code
      (A-01). Verify the app-layer ownership holds in staging.
- [ ] Confirm Celery beat is scheduled to redispatch queued/stale job rows.

## Phase 2 — Build & deploy

- [ ] **Backend image** builds from `backend/Dockerfile` (non-root user, per
      `7fa3a84`). Confirm it runs as non-root in the container.
- [ ] **Video worker image** builds from `backend/VideoWorker.Dockerfile` (non-root,
      Chromium flags, renderer bundled).
- [ ] **Frontend** builds (`npm run build`); deploy the static output (or `frontend/Dockerfile`).
- [ ] Deploy via `docker-compose.yml` (frontend, backend, worker, redis) or the
      platform's equivalent. Confirm all services are healthy.
- [ ] Confirm the worker can reach the renderer project path (the "Remotion renderer
      project is missing" guard in `video.py` must not fire).

## Phase 3 — Configuration

- [ ] `CONTENT_PROVIDER=openai`, `OPENAI_API_KEY` set for backend + worker.
- [ ] `SARVAM_API_KEY` set for the worker (TTS).
- [ ] `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`,
      `SUPABASE_DB_URL`, `SUPABASE_STORAGE_BUCKET` set on backend + worker.
- [ ] `REDIS_URL` set; broker + result backend reachable.
- [ ] `QUOTA_MAX_ACTIVE_JOBS`, `QUOTA_DAILY_JOBS`, `RETENTION_DAYS` configured.
- [ ] `CORS_ORIGINS` set to the staging frontend origin.
- [ ] `CHROME_BIN` set on the worker.

## Phase 4 — Post-deploy smoke checks (map to the runbook)

Run these against staging. Each corresponds to an item in
`docs/live-verification-runbook.md`.

- [ ] **Item 1 — Provider generation:** submit a real topic; confirm `planning →
      researching → drafting → verifying` progresses and a script is produced.
- [ ] **Item 2 — TTS:** confirm audio chunks are synthesized and reassembled.
- [ ] **Item 3 — Rendering:** confirm the final MP4 renders and decodes; subtitles
      (VTT) produced.
- [ ] **Item 4 — Concurrency:** fire concurrent requests near the quota limit;
      confirm the second gets `429`, no overshoot.
- [ ] **Item 5 — Storage/CORS:** load the video + VTT in a browser; confirm the
      subtitle track loads (`readyState=2`); delete a job and confirm cleanup.
- [ ] **Item 6 — Crash-recovery:** kill the worker mid-job, restart, confirm
      checkpoint recovery.
- [ ] **Item 7 — Non-root runtime:** confirm backend + worker run as non-root.
- [ ] **Item 8 — MVP acceptance:** complete one real lesson end-to-end; verify the
      full deliverable contract (`docs/live-verification-runbook.md` Item 8):
      video, subtitles, TTS audio, notes PDF, exactly 3 revision questions, cited
      claims, coverage complete.

## Phase 5 — Rollback plan

- [ ] Previous image/revision pinned and redeployable.
- [ ] Database migrations are **forward-only** for this deploy (no destructive
      migration without a rollback script).
- [ ] Checkpoint table is additive-safe (replacement uses upsert, not delete-then-insert
      without the cancel guard).
- [ ] Rollback command documented and tested in staging before go-live.

## Security pre-flight (staging)

- [ ] No secrets in logs or error responses.
- [ ] Auth: confirm a missing/invalid Bearer token returns 401; valid token resolves
      the Supabase user.
- [ ] Authorization: confirm a user cannot read/cancel/delete another user's job.
- [ ] Quota: confirm over-limit returns 429 under concurrency.
- [ ] SQL: confirm no string-concatenated queries (all parameterized).

## Go-live gate

All Phase 4 smoke checks `VERIFIED` (or `PARTIAL` with documented acceptance), the
security pre-flight passes, and a teacher has reviewed at least one real generated
lesson (content quality is LLM-bound: R02/R03/R05) before promoting to production.
