# Hindi AI Teacher

Hindi/Hinglish educational lessons whose **duration follows the relevant teaching content**, not a fixed time window. Learning completeness and factual accuracy take priority over video length.

## Implemented upgrade

- Education-level-aware scope planning **before** research and scripting: subtopics, assessable objectives, research queries and explicit out-of-scope exclusions.
- Per-subtopic trusted-source research, evidence-grounded scripts, claim verification and semantic coverage assessment with exact teaching spans and claim IDs.
- Targeted correction of a failing subtopic; missing scope blocks delivery. Model-generated citations are replaced with retrieved metadata.
- Content-driven scene counts and duration estimates; Sarvam chunked speech; measured audio drives scene frame counts and composition length.
- Checkpointed scene rendering, streamed media transfers, FFmpeg final assembly, full-narration Hindi SRT/VTT subtitles.
- Complete verified lesson transcript/visual explanations/source attribution in notes and a Unicode, Devanagari-shaped PDF; exactly three final revision questions.
- Celery/Redis orchestration with PostgreSQL checkpoints/session locks, durable queued-job recovery, cancellation, explicit resume, bounded network retries and persisted progress.
- Authenticated dashboard uses real API state, not timer-based demo progress. Browser requests use same-origin `/api/topics` through a server-side Next.js proxy.

**Status:** implementation and deterministic tests, not production certification. No live provider-generated video has been produced or inspected in this change. The scope/entailment checks remain model-assisted; see [limitations and audit](docs/implementation-report.md). Do not equate mocked integration tests with live E2E success.

## Architecture

```text
Student topic + selected level → Scope/objectives → Trusted research/evidence
 → Per-subtopic script → Claim verification → Semantic coverage/targeted repair
 → Chunked Sarvam TTS → Measured audio → Scene Remotion renders → FFmpeg
 → Rendered coverage validation → Complete notes/PDF → Atomic delivery
```

Next.js → FastAPI → Supabase Auth/PostgreSQL; Redis/Celery handles background work. Media stays in private Supabase Storage, accessed through short-lived signed URLs.

## Setup (staging first)

1. Copy `.env.example` to `.env`. Configure Supabase URL/anon key, a **server-only privileged** database connection and service-role key, OpenAI-compatible content credentials, Tavily and/or Serper, and Sarvam credentials.
2. Review and apply `supabase/migrations/0001` through `0004` **in order** in a staging Supabase database. No migration or production configuration is automatically applied.
3. Create private `generated-media` Storage bucket. Configure student Auth redirect URLs for the deployed dashboard origin and email sign-in. Never expose DB/service-role/provider keys in browser environment variables.
4. Run `docker compose up --build`. The local worker includes a single embedded beat scheduler (`--beat`) for durable dispatch; run exactly one scheduler. For larger deployments separate beat from workers.
5. Frontend: `http://localhost:3000`; API documentation: `http://localhost:8000/docs`. Configure `INTERNAL_API_BASE_URL` to the backend's server-side address. Public Supabase browser values are build-time Docker arguments: rebuild frontend when changing them.

Without Docker:

```bash
python -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
cd backend
../.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
# Separate terminals from backend/, with Redis and environment configured:
../.venv/bin/celery -A app.tasks.celery_app:celery_app worker --beat --concurrency=1 --loglevel=INFO
# frontend/:
npm ci && npm run dev -- --hostname 0.0.0.0
# backend/video_renderer/:
npm ci
```

Native workers need FFmpeg/ffprobe, Node 22, Chromium, Noto Sans and Noto Sans Devanagari fonts. Set `CHROME_BIN` when Chromium is not auto-detected. Both `.env` lookup and prompt paths assume backend working directory for Python commands. The worker image includes prompts and fonts.

## Tests

```bash
cd backend && ../.venv/bin/pytest -q
cd ../frontend && npm ci && npm run lint && npx tsc --noEmit && npm run build
cd ../backend/video_renderer && npm ci && npm run test:contract
```

Hindi PDF tests require Noto fonts (CI installs `fonts-noto-core`); alternatively set `PDF_DEVANAGARI_FONT` and `PDF_LATIN_FONT`. Tests skip that specific font-dependent check when unavailable. Providers are mocked; tests do not spend API budgets. See [audit/report](docs/implementation-report.md) for actual run results and exclusions.

## Documentation

[Architecture](docs/architecture.md) · [API](docs/api.md) · [Database](docs/database.md) · [Video assembly](docs/video-assembly.md) · [Roadmap](docs/roadmap.md) · [Audit and limitations](docs/implementation-report.md)
