# Database and migration

Existing migrations are preserved:

1. `0001_initial_schema.sql`: profiles, jobs and citations, original owner RLS.
2. `0002_research_sources.sql`: retrieved evidence records.
3. `0003_fact_check_results.sql`: legacy fact-check result contract.
4. **New** `0004_dynamic_coverage.sql`: expanded states, checkpoints and final coverage/duration.

Apply in order to staging first. No migration has been applied by the implementation agent. Worker DB connections need a privileged server-only role and direct or session-mode PostgreSQL access for session advisory locks. API pool connections configure JSON codecs; worker connections explicitly serialize/deserialize JSON instead.

## Added job columns

| Column | Purpose |
| --- | --- |
| `progress jsonb` | Merged real stage counters and interim coverage, initially `{}` |
| `topic_plan jsonb` | Validated scope, subtopics, objective IDs and queries |
| `coverage_report jsonb` | Final content/rendered coverage gate report |
| `duration_seconds double precision` | Positive measured artifact duration, nullable; no ceiling |
| `subtitles_vtt_path text` | Private browser-compatible subtitle object |
| `cancel_requested boolean` | Cooperative cancellation flag |

The state check adds planning, TTS, validating, retrying, needs_review and cancelled. Initial statuses are retained. Script duration is not constrained in SQL.

## `pipeline_checkpoints`

Primary key `(generation_job_id, checkpoint_key)`; `result jsonb`, `created_at`. Keys contain a versioned stage prefix and SHA-256 input digest. Research results contain retrieved text/URL/title/publisher/query/provider/trust/retrieval metadata. Script, fact report, surface fact report and coverage assessment checkpoints retain provenance. Audio/render checkpoints contain immutable Storage paths. A successful final delivery stores final script, topic plan, coverage, notes, quiz and artifact paths atomically on the job row.

The integrated pipeline uses these per-subtopic evidence/report checkpoints, not the legacy `research_sources` and `fact_check_results` save methods; those existing services/tables remain available for their callers. There is no promise of a second mirrored claim index in `source_citations`; build reporting from checkpoint reports and final citations.

Checkpoints have RLS enabled and no anon/authenticated privileges. Browser clients can only read their own jobs; direct browser job writes are revoked in migration 0004 so a student cannot mark their own job completed or replace verified artifact paths. API performs authenticated, owner-checked writes using the server DB role. Keep that role out of the browser.

## Retention and recovery

Session advisory locks fence duplicate task execution; use session-capable connections, not transaction pooling. PostgreSQL is the durable job source of truth, Redis is transport. Successful checkpoints are immutable. Explicit review resume selectively removes failed-subtopic research/script checkpoints; valid other subtopics survive.

Temporary local assets are cleaned by context managers and rendered scene audio is removed after upload. Remote chunks/checkpoints are intentionally retained for resume. Configure a retention/lifecycle job for abandoned/expired jobs and their **job-prefixed** private Storage objects; do not delete active or resumable assets. Automated remote garbage collection and per-user quotas are not yet implemented. Backup DB metadata consistently with Storage retention.

## Validation still required

Migration syntax/privilege semantics and advisory-lock recovery have not been exercised against a live Supabase/PostgreSQL instance in this environment. Unit tests mock the DB. Perform staging migration, ownership/RLS tests, cancellation races, session-loss and Redis redelivery tests before rollout. Restoring the old status constraint requires migrating new-state jobs first; there is no automatic destructive rollback.

## Optional curriculum context (R03)

Migration 0005_scope_context.sql adds a non-null JSONB scope_context with an open_topic default. New API requests need no syllabus. Explicit syllabus_aligned requests carry bounded curriculum text plus a source label and optional source reference. The API validates and persists this context; the worker includes it in plan/audit cache keys and passes it to both planner and adversarial reviewer. The migration is not applied automatically. File upload/parsing is not implemented by this JSON-text contract. Source labels/references are caller-supplied metadata and do not establish authority.
