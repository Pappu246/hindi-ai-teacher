# Hindi AI Teacher

Hindi-first AI Teacher that creates fact-checked 3–5 minute Hindi/Hinglish explainer videos for students.

## MVP scope
- Single-topic explainer video for a selected class/level.
- Trusted-source research, claim-level fact checking, and citations.
- Hindi/Hinglish teacher script, Hindi subtitles, simple visuals, Hindi TTS.
- Short notes, exactly three revision questions, and downloadable PDF notes.
- Async generation through Celery + Redis; artifacts in private Supabase Storage.

## Architecture
```text
Student -> Next.js + TypeScript + Tailwind -> FastAPI
                                      |-> Supabase Auth / PostgreSQL / Storage
                                      |-> Redis -> Celery worker
                                                Research -> Script -> Fact-check
                                                -> Visual plan -> Hindi TTS
                                                -> Remotion/FFmpeg -> QA -> Delivery
```

## Structure
- `frontend/`: Next.js App Router application
- `backend/`: FastAPI API, settings, services, tests
- `supabase/migrations/`: PostgreSQL schema and RLS
- `prompts/`: versioned prompt templates
- `docs/`: architecture, API, database, roadmap
- `docker-compose.yml`: frontend, API, Redis and worker

## Quick start
1. Copy `.env.example` to `.env` and configure Supabase and research provider values.
2. Apply `supabase/migrations/0001_initial_schema.sql`, `0002_research_sources.sql`, and `0003_fact_check_results.sql` in the Supabase SQL Editor.
3. Run `docker compose up --build`.
4. Frontend: http://localhost:3000 | API docs: http://localhost:8000/docs | Health: http://localhost:8000/health

Backend without Docker:
```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Frontend without Docker: `cd frontend && npm install && npm run dev`.

## Backend topic API

All topic endpoints require a Supabase Auth access token in the Authorization Bearer header.

- `POST /api/topics`: create a queued topic job (HTTP 202)
- `GET /api/topics/{id}/status`: get job status
- `GET /api/topics/{id}/video`: get a signed video URL after completion
- `GET /api/topics/{id}/notes`: get notes and a signed PDF URL after completion
- `GET /api/topics/{id}/quiz`: get exactly three revision questions after completion

See [docs/api.md](docs/api.md) for endpoint details.

## Web research layer

The `backend.app.services.research` module creates three focused queries per topic (fundamentals, mechanism, and applications), searches with Tavily or Serper, extracts provider-returned evidence text, deduplicates URLs, and ranks trusted educational/government/academic domains ahead of less authoritative sources.

Configure `RESEARCH_PROVIDER=tavily` or `serper`, plus the corresponding `TAVILY_API_KEY` or `SERPER_API_KEY`. Call `ResearchService().research_and_save(...)` from the generation worker. Retrieved evidence is stored in `research_sources`; claim-level citations remain the responsibility of fact-checking.

## Hindi teacher script generation

`backend.app.services.content.ContentGenerationService` converts a topic and retrieved evidence records into a validated scene-wise JSON script. It applies the fixed class-wise language policy, requires citation IDs on every scene, rejects IDs not present in the supplied evidence set, and returns source metadata copied from evidence records. Output contains 3–12 scenes, a 180–300 second duration, slide text, visual directions, and exactly three revision questions.

Configure `CONTENT_PROVIDER=openai`, `OPENAI_API_KEY`, `OPENAI_BASE_URL`, and `CONTENT_MODEL`. The current adapter supports OpenAI only. See [docs/content-generation.md](docs/content-generation.md).

## Claim-level fact-checking

`FactCheckingService.verify_script(script, evidence_sources)` extracts atomic claims, verifies them against retrieved evidence, checks source IDs and verbatim evidence excerpts, and removes unsupported/unverified claims from publishable narration. See [docs/fact-checking.md](docs/fact-checking.md). This is LLM-assisted verification, not a guarantee of truth.

## Hindi/Hinglish voice-over (Sarvam AI)

`backend.app.services.tts.SarvamTTSService` converts verified scene narration into speech with Sarvam Bulbul and uploads audio segments to the private `generated-media` Supabase Storage bucket.

Configure:
- `SARVAM_API_KEY` (backend secret)
- `SARVAM_MODEL=bulbul:v4-flash`
- `SARVAM_SPEAKER=shubh_enhi_ads`
- `SARVAM_LANGUAGE_CODE=hi-IN`
- Optional voice controls: `SARVAM_PACE`, `SARVAM_PITCH`, `SARVAM_LOUDNESS`, `SARVAM_TEMPERATURE`
- Optional remote pronunciation dictionary: `SARVAM_DICT_ID` (must already exist in Sarvam)
- Audio settings: `SARVAM_AUDIO_CODEC=wav`, `SARVAM_SAMPLE_RATE=22050`

Example worker-side call:
```python
audio_assets = await SarvamTTSService().synthesize_script(
    generation_job_id=job.id,
    script=verified_script,
)
```

The service expands explicitly tagged `<formula>...</formula>` spans, applies a configurable whole-word pronunciation dictionary, splits narration to Sarvam's 2,500-character REST limit, and stores one private object per scene/chunk. It returns storage paths and metadata, not public URLs. It is not yet wired into Celery or generation-job persistence. See [docs/hindi-tts.md](docs/hindi-tts.md).

## Supabase setup

1. Create a Supabase project and copy its Project URL and anon key.
2. Copy the PostgreSQL connection string from Project Settings → Database → Connection string into `SUPABASE_DB_URL`.
3. Run migrations `0001_initial_schema.sql`, `0002_research_sources.sql`, and `0003_fact_check_results.sql`.
4. Create a **private** Storage bucket named `generated-media`.
5. Set Supabase, research, content, and Sarvam secrets in local `.env`.

Keep the service-role key, database password, Tavily key, Serper key, OpenAI key, and Sarvam key backend-only. Never prefix them with `NEXT_PUBLIC_`.

## Checks
- Backend: `cd backend && pytest`
- Frontend: `cd frontend && npm run lint && npm run build`
- Compose syntax: `docker compose config`

## Security and current limitations
- `.env*` is ignored except `.env.example`.
- User-owned jobs are scoped through Supabase Auth and RLS.
- Search provider content is untrusted input and is not automatically treated as fact.
- Topic API currently queues jobs but does not yet enqueue Celery generation tasks. Research, script generation, fact-checking, TTS and rendering still need end-to-end pipeline integration.
