# MVP roadmap

## Foundation in this PR
- [x] Next.js + TypeScript + Tailwind scaffold
- [x] FastAPI service, settings, logging, health test
- [x] Supabase schema, indexes, RLS baseline
- [x] Docker Compose: frontend, backend, Redis
- [x] Environment template and documentation

## Feature sequence
1. [ ] Supabase Auth and protected sessions
2. [ ] Trusted research adapters and source extraction
3. [ ] Level-aware Hindi/Hinglish script generation
4. [ ] Claim-level verification and citation validation
5. [ ] Celery task orchestration, retries, progress, idempotency
6. [ ] Hindi TTS and pronunciation dictionary
7. [ ] Visual scene planner and Remotion/FFmpeg renderer
8. [ ] Hindi subtitle timing validation
9. [ ] Notes, three revision questions, PDF export
10. [ ] End-to-end quality gates, quotas, observability, deployment

Release gates: no unsupported claim reaches narration; important claims have valid citations; pronunciation/subtitles pass review; default duration is 3–5 minutes; user artifacts are access-controlled.
