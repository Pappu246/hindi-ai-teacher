# Dynamic topic-coverage architecture

## Contracts and order

`Pipeline.run` in `backend/app/services/pipeline.py` is the integrated entry point. The student-selected education level is authoritative (not guessed from a topic name). `CoverageService.plan` returns a validated `TopicPlan`: original topic/level, scope, unique subtopic IDs, unique objective IDs, objective kinds, research queries and out-of-scope exclusions. This happens **before** research and script generation.

Objective kinds cover definition, concept, steps, example, application, formula, derivation, code, diagram, misconception and recap as appropriate. The model identifies relevance; there is not yet a curriculum-backed exhaustive ontology. The planner cannot mathematically certify that it identified every relevant subtopic.

For each subtopic:

1. Research queries through the existing ResearchService; pipeline accepts only sources whose existing domain trust policy gives trust score 1. Source URL hashes provide stable citation IDs; complete retrieved metadata and evidence are stored in checkpoint results. Tavily raw content is requested/preferred; Serper may supply snippets. No search answer is treated as evidence.
2. Generate the full subtopic script using scope/objectives, prior/next subtopic titles, the education-level policy and actual retrieved evidence. No lesson-duration target or scene-count ceiling is supplied.
3. Existing fact-check service extracts claims and checks source-specific supporting excerpts against retrieved text. Unknown IDs, fabricated excerpts, missing verdicts and unsupported claims fail delivery. A verdict is not independent evidence: an actual source excerpt is required. Entailment remains model-assisted and can still be wrong.
4. The integrated gate additionally demands supported claim spans covering all alphanumeric narration. This catches silent extraction omissions, but is intentionally strict and can over-block greetings, transitions, titles and other nonfactual text. Visible teaching text and quiz answers/explanations are also checked separately. Legacy `passed_with_removals` is not sufficient for integrated delivery: correction is required so teaching scope cannot silently shrink.
5. Semantic objective assessment requires every objective exactly once, an actual teaching excerpt, matching scene and supported claim IDs. Keyword presence is **not** proof of teaching. Missing/shallow objectives trigger a second, targeted generation attempt with feedback; valid prior sections stay cached. Persistent failures go to `needs_review`.

## Media and delivery

Scenes are globally renumbered only after all sections pass. Final revision questions are selected across the lesson, exactly three; they are not an additional unverified generation. Duration estimates sum content estimates; final duration comes from ffprobe, not those estimates.

TTS consumes bounded text chunks, each independently checkpointed and uploaded. Renderer downloads/normalizes one scene at a time, measures its audio, renders a content-addressed MP4 chunk, checkpoints it, then uses a concat manifest for final assembly. Compositions derive frame count from measured audio. Transfers and child-process logs are streamed/file-backed rather than loading whole long media into RAM.

Final scene IDs are compared with the verified plan/sections, followed by full-content notes/PDF generation. Only `PostgresStore.complete` publishes `completed`, paths and final coverage together; rendering alone returns `rendered`. Cancellation is rechecked before checkpoint writes and final delivery. The dashboard displays stored stages/counters, no synthetic percentage; 100% is reserved for completed delivery.

## Recovery and concurrency

- FastAPI writes a durable `queued` row before attempting immediate Celery publication. Beat dispatches queued and stale in-flight rows every 30 seconds; stale means no update for five minutes, **not** a video-length constraint.
- A PostgreSQL session advisory lock per job prevents concurrent duplicate consumers. Database session termination releases the lock after worker death. Use a direct/session-mode DB connection, never transaction pooling for workers.
- `pipeline_checkpoints` stores successful content-hashed stage results. A failed operation has no successful checkpoint. TTS chunks and rendered scenes are independently cached. At-least-once provider invocation is still possible if a worker dies between provider success and DB checkpoint persistence; Sarvam exactly-once charging is not promised.
- Transient network/429/server failures retry three times with exponential backoff. Permanent failures become `failed`, content gaps become `needs_review`. Explicit resume retains valid content; for review failures it clears only failed-subtopic research/script checkpoints.
- Cancellation is cooperative at stage/chunk boundaries. Running external HTTP/media operations may finish before stopping. Subprocess timeout kills its process group, retains successful checkpoints and permits recovery. There is no whole-lesson Celery time limit.

## Resource/deployment boundaries

Start with one worker process and one beat scheduler; Remotion concurrency is 2. Redis visibility timeout is a transport lease, not a content cap: session locks prevent duplicate rendering when a long-running job is redelivered. Worker-loss behavior, DB locks, RLS and broker leases still need real-service integration/load tests.

Provider context/output/request limits and finite disk/memory remain real. A truncated/malformed model response fails schema validation; it is not silently shortened. Media operations can time out and resume. FFmpeg final assembly needs disk proportional to lesson size, and script metadata/notes currently remain in memory. Increase disk or subdivide oversized planning/subtopic requests and resume; automatic recursive scope splitting is not implemented. No claim of unbounded physical capacity is made.
