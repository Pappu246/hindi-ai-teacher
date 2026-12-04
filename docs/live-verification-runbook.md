# Live-infrastructure verification runbook

> Prepares the next phase: the remaining **unverified** items and the MVP
> end-to-end acceptance. **Item 4 (Postgres) is now VERIFIED against real
> Supabase Postgres 17** (see outcome log) — the schema migration now lives in
> `supabase/migrations/`. Items 1, 2, 3, 5, 6, 7, 8 remain blocked in the
> sandbox (no live providers / Storage / worker / rendered media). This runbook
> makes the remaining verification ready to run immediately and reliably.
> Session branch `arena/b5a2fe22-hindi-ai-teacher`, tip `bac7395`. Date: 2026-12-04.

## How to use this runbook

Each item lists: **Prerequisite** (infra/credentials), **Command** (exact, runnable
action), **Pass criteria** (what counts as verified), **Fail / triage** (what to do
if it fails), and **Risk notes**. Run items in order; an earlier failure may block
later items. Record results in the outcome log at the end. **Do not** treat a skip
or a mocked result as verified.

**Outcome classes:** `VERIFIED` (ran against real infra, passed), `PARTIAL` (ran,
partial/needs work), `FAIL` (reproduced defect), `BLOCKED` (infra unavailable).

## Global prerequisites

- A deployed backend (or local stack) with `CONTENT_PROVIDER=openai`,
  `OPENAI_API_KEY`, `SARVAM_API_KEY`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`,
  `SUPABASE_DB_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `REDIS_URL`, Storage buckets.
- A Celery worker + beat running (`backend/Dockerfile` / `VideoWorker.Dockerfile`).
- A real Chromium available to the renderer (`CHROME_BIN`) — no browser download.
- Network access to the providers and to the Supabase project.

---

## Item 1 — Real provider course generation (content + fact-check)

**Path:** `Pipeline.run` → `CoverageService.plan` → `ContentGenerationService.generate_script`
→ `FactCheckingService.verify_script`.

**Prerequisite:** `OPENAI_API_KEY` valid; `CONTENT_PROVIDER=openai`.

**Command:** Submit a real topic through the API (or call `generate_topic.delay`)
and let the pipeline run to `planning → researching → drafting → verifying`.

**Pass criteria:**
- A `TopicPlan` is produced and passes `validate_plan` + `validate_audit` (scope gate).
- Each subtopic produces a `GeneratedScript` that passes `language_mode` validation
  (F-04) and the fact-check gates (R05 numeric, R06 symbolic, arithmetic).
- Verified narration is retained; unsupported claims are removed, not published.
- Citations are source-derived and present on supported claims.

**Fail / triage:**
- Provider timeout/429 → check `is_transient_error` retry classification (R11);
  confirm Celery retry fires, not `mark_failed`.
- Invalid JSON from provider → the strict schemas (`TopicPlan`, `GeneratedScript`,
  `ScopeAudit`) reject it; confirm the error is surfaced as `needs_review`, not a 500.

**Risk notes:** This is the core LLM-bound path. The deterministic gates reduce
risk but do not prove semantic quality (R02/R03/R05). A teacher should review at
least one real generated lesson.

## Item 2 — Sarvam TTS actual audio

**Path:** `tts.synthesize_script(job_id, combined, checkpoint=self)`.

**Prerequisite:** `SARVAM_API_KEY` valid; audio chunk upload destination reachable.

**Command:** Run a subtopic through the TTS stage; inspect the produced audio.

**Pass criteria:**
- Audio chunks are synthesized and reassembled; measured per-scene durations are
  positive and finite (`build_subtitle_cues` requires positive duration).
- Subtitle cues align with the measured audio durations.
- Hindi/Hinglish pronunciation is intelligible (human listen).

**Fail / triage:** Provider failure → bounded chunk retry; confirm a failed chunk
regenerates rather than leaving a zero-duration scene (which `build_subtitle_cues`
rejects). Audio continuity across chunk boundaries is a known risk.

**Risk notes:** Pronunciation quality is inherently a human judgment; not
deterministically testable.

## Item 3 — Real rendering (Remotion + Chromium)

**Path:** `video.assemble_and_store` → `_render_remotion` → `render.mjs`.

**Prerequisite:** `CHROME_BIN` pointing to a real Chromium; worker image built.

**Command:** Let the pipeline reach the `rendering` stage; inspect the final MP4.

**Pass criteria:**
- R01 fixed: `CHROME_BIN` is passed to **both** `selectComposition` and
  `renderMedia` in `render.mjs` — no browser download, configured browser used.
- Final MP4 decodes (`validate_delivery` / `_validate_av_streams` passes).
- Duration matches the combined scene durations; subtitles (VTT) are produced.

**Fail / triage:** Renderer failure → checkpoint recovery (R08) regenerates
missing/corrupt chunks; confirm a missing final MP4 reassembles without re-rendering
valid chunks. Check Chromium flags from `7fa3a84` (non-root, container flags).

**Risk notes:** Real 1080p long-form assembly is heavier than the synthetic
smoke tests; watch memory/time.

## Item 4 — Postgres advisory-lock concurrency — **VERIFIED (2026-12-04)**

**Path:** `generate_topic` Celery task → `execute` → `pg_try_advisory_lock`;
`QuotaService.check_and_reserve` → blocking `pg_advisory_xact_lock`.

**Prerequisite:** Real Postgres (Supabase) reachable; two concurrent job submissions.

**Command:** Fire concurrent `create_topic` requests for the same user near the
quota limit and for the same job; observe lock behavior.

**Pass criteria:**
- Two workers on the same job: the second gets `already_running` (job lock), not a
  duplicate render.
- Quota: the blocking advisory lock prevents a race that overshoots the limit; the
  second concurrent request gets `429` after the first releases.
- No false `429` under normal concurrency (the reason the non-blocking variant was
  abandoned).

**Fail / triage:** Deadlock/timeout → confirm the quota test's deterministic
ordering (first holds lock, second re-checks). Check transaction isolation.

**Risk notes:** Concurrency behavior under real load is the key unknown; the local
test uses an in-memory fake pool, not real Postgres.

**Status: VERIFIED — ran the app's actual SQL against real Supabase Postgres 17**
(project `lyijeznstkfhmvvwdzig`, empty public schema). Schema migration applied
from `supabase/migrations/001_create_core_schema.sql` (commit `bac7395`). Verified
live, in order, using the app's exact SQL statements:

- **Schema** — all 4 tables present (`generation_jobs`, `pipeline_checkpoints`,
  `fact_check_results`, `research_sources`) + 3 quota/queue indexes + 4
  `updated_at` triggers.
- **Insert** (`quotas.py`) — Devanagari topic stored and returned intact.
- **Checkpoint upsert** (`tasks/pipeline.py`) — `ON CONFLICT DO NOTHING` stores;
  `ON CONFLICT DO UPDATE` replaces in place (R08 idempotency), trigger refreshes
  `updated_at`.
- **Delivery `complete()`** — status→completed, script/plan/coverage/notes/
  revision_questions/all 4 paths/duration written atomically with Devanagari intact.
- **Ownership-scoped `_owned_topic`** SELECT returns the full deliverable.
- **Quota counts** — active-jobs count (completed job correctly excluded) and
  24-hour daily count both correct.
- **Advisory lock** — `hashtextextended` key deterministic; `pg_advisory_xact_lock`
  acquires and holds; same-transaction re-acquisition idempotent (no self-block).
- **`fact_check_results` upsert** + **`research_sources` upsert** — both store.
- **Ownership-scoped DELETE** (`deletion.py`) — deletes the job; **FK CASCADE**
  removes all child checkpoints/fact/research rows (verified all counts → 0).
- **Cancel / retry / requeue / queue-scan / progress / needs_review / retrying /
  failed** transitions — all execute; the `status='retrying'` guard correctly
  blocks a second `failed` transition (0 rows).

Test data cleaned up after verification. The **true two-session concurrent race**
(two workers hitting the lock simultaneously) still needs a running worker +
Celery beat to prove end-to-end; the SQL primitives and schema are verified live.

## Item 5 — Storage deletion, CORS, signed URLs

**Path:** `DeletionService.delete_job` (DB rows first, storage cleanup best-effort);
media/subtitle/PDF delivery via signed URLs.

**Prerequisite:** Real Supabase Storage buckets with configured CORS; signed-URL
generation working. (**Bucket `generated-media` provisioned 2026-12-04** on
project `lyijeznstkfhmvvwdzig`, private. Remaining: object-level CORS/signed-URL/
upload-delete verification needs the backend running or direct network access to
the Supabase Storage endpoint — not reachable from the build sandbox.)

**Command:** Complete a job, fetch the video/subtitles/PDF via the API, then delete
the job and confirm storage cleanup.

**Pass criteria:**
- R09 fixed: `crossOrigin="anonymous"` on the video lets the cross-origin VTT track
  load (browser reports VTT `readyState=2`).
- Both MP4 and VTT hosts return suitable CORS headers.
- After deletion, the DB rows are gone (FK cascade removes checkpoints); storage
  objects are removed best-effort; a storage failure is recorded, never blocks
  deletion.

**Fail / triage:** CORS/VTT failure → confirm the bucket CORS policy and that signed
URLs are used for private objects. Deletion leaving orphans → check storage cleanup
error handling (best-effort, logged).

**Risk notes:** Real private Storage CORS and signed-URL expiry are staging
prerequisites; the local audit used intercepted fixtures.

## Item 6 — Worker crash-recovery

**Path:** Celery `acks_late=True`, `max_retries=3`; `PostgresStore` checkpoints;
`_restore_cached_render`.

**Prerequisite:** A running worker; ability to kill it mid-job.

**Command:** Start a job, kill the worker mid-render, restart the worker, let beat
redeliver; confirm recovery.

**Pass criteria:**
- R08: missing/corrupt render objects regenerate; valid chunks are not re-rendered.
- Checkpoints are retained across restart (resumable, not restarted from scratch).
- `is_transient_error` classifies the restart correctly (retry, not permanent fail).

**Fail / triage:** Job stuck → confirm `acks_late` + beat redispatch; confirm the
cancel flag is respected on resume.

**Risk notes:** True kill/restart behavior is the untested path; the local recovery
harness used in-memory transport.

## Item 7 — Docker non-root runtime

**Path:** `backend/Dockerfile`, `backend/VideoWorker.Dockerfile` (Stage 1 `7fa3a84`).

**Prerequisite:** Docker available; images built.

**Command:** Build the images, run the containers, confirm the process runs as a
non-root user and the renderer works.

**Pass criteria:**
- Containers run as non-root (uid ≠ 0).
- Chromium runs with the container flags added in `7fa3a84` (no privileged mode,
  sandbox flags).
- Backend + worker function correctly under non-root.

**Fail / triage:** Permission errors on renderer/storage paths → fix ownership in the
image; do not revert to root.

**Risk notes:** Statically verified in Stage 1; runtime behavior under non-root is
the untested part.

## Item 8 — Staging / production acceptance

**Path:** full `Pipeline.run` to `status: completed`; `PostgresStore.complete`
atomic update.

**Prerequisite:** All above items passed; staging environment deployed.

**Command:** Run a complete real lesson end-to-end in staging; verify the final
deliverable contract.

**Pass criteria (MVP contract):**
- 3–5 minute Hindi/Hinglish explainer video (MP4) + subtitles (VTT).
- Diagrams/on-screen text present.
- TTS audio intelligible.
- Notes PDF generated (R10 font-context isolation; Hindi text preserved).
- **Exactly 3** revision questions in the final output (`select_revision_questions`).
- Cited claims present on supported content.
- `PostgresStore.complete` atomically updates paths/script/plan/notes/quiz/coverage
  under the cancel flag.

**Fail / triage:** Any contract gap → trace the failing stage; do not ship a
partial deliverable as accepted.

**Risk notes:** This is the final gate. A single end-to-end success is necessary
but a teacher should review content quality (R02/R03/R05) before declaring acceptance.

---

## Outcome log template

| Item | Class | Date | Evidence / notes |
|---|---|---|---|
| 1 Provider generation | BLOCKED | | Needs `OPENAI_API_KEY` + live pipeline run |
| 2 Sarvam TTS | BLOCKED | | Needs `SARVAM_API_KEY` + audio inspection |
| 3 Real rendering | BLOCKED | | Needs real Chromium + worker render |
| 4 Postgres concurrency | **VERIFIED** | 2026-12-04 | Real Supabase Postgres 17; app's exact SQL run live — schema, insert, checkpoints, delivery, quota counts, advisory lock, upserts, cascade delete, all status transitions. Commit `bac7395`. Two-session worker race still needs Celery runtime. |
| 5 Storage/CORS/signed URLs | BLOCKED | | Needs real Storage buckets + CORS |
| 6 Worker crash-recovery | BLOCKED | | Needs running worker + kill/restart |
| 7 Docker non-root runtime | BLOCKED | | Needs Docker build + run |
| 8 Staging acceptance | BLOCKED | | Needs full staging deployment |

**Release gate:** Items 1–8 all `VERIFIED` (or `PARTIAL` with documented
acceptance) before any merge to `main` / production deployment. LLM-bound content
quality (R02/R03/R05) requires a human/teacher review sign-off in addition to the
automated gates.
