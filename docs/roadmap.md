# Roadmap and release gates

## Implemented in the dynamic-coverage upgrade

- Preserve the nine-PR scaffold/service stack without merging its PRs.
- Remove application lesson-duration targets and scene-count ceilings.
- Plan scope/objectives before research; generate and check subtopics independently.
- Require claim-source excerpts and semantic teaching-span coverage before media generation.
- Chunk/checkpoint Sarvam speech and scene rendering; measured audio drives duration.
- Detect missing final scenes, gate delivery on coverage and full notes/PDF, exactly three revision questions.
- Durable background dispatch, duplicate session locks, stage persistence, bounded retries, cooperative cancel/resume.
- Authenticated real-state dashboard with playback/subtitles, notes/PDF and citations.
- Deterministic unit/mocked integration tests and expanded CI.

## Next: staging/provider acceptance (release blocking)

1. Review/apply migrations in staging; exercise owner RLS, direct-browser write denial, signed URL access/expiry and session-mode locks.
2. Configure approved credentials and budgets. Generate small/medium/large/complex undergraduate lessons; inspect actual video/audio/PDF artifacts. Unit/mocked tests do not replace this step.
3. Human-review scope against an education-level curriculum and evidence, claim entailment, examples/derivations/code, Hindi pronunciation, diagram correctness and subtitle timing.
4. Profile strict span gates: they can reject nonfactual transitions/labels. Add a reviewed factual/nonfactual span classifier with conservative omission controls, not a keyword bypass.
5. Kill workers during TTS/render, drop DB/broker connections, test at-least-once replay, retry exhaustion, cancel/resume races, ENOSPC and cleanup.
6. Add automatic recursive scope/context subdivision for provider output/context exhaustion. Current oversized responses fail recoverably, not by shortening the lesson.

## Further hardening

- Hindi-capable forced alignment; richer verified diagrams/formula/code renderers.
- Stream/paginate very large script metadata and PDF notes; remote/object-store final assembly or larger scratch storage.
- Automated job-aware remote retention and abandoned local-directory cleanup.
- Per-user budgets/quotas, admission control, rate limiting and abuse prevention before public launch.
- Independent human/curriculum scope approval and evidence-entailment audit, not an additional LLM treated as independent proof.
- Real PostgreSQL/Redis/Supabase integration CI and credential-gated, budget-controlled provider E2E acceptance.

Release only when complete relevant scope, evidence provenance, correct educational content and rendered artifact quality are demonstrated. There is no fixed video-length acceptance window.
