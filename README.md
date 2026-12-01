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
2. Apply `supabase/migrations/0001_initial_schema.sql` and `0002_research_sources.sql` in the Supabase SQL Editor.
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

Configure:
- `RESEARCH_PROVIDER=tavily` or `serper`
- `TAVILY_API_KEY` for Tavily
- `SERPER_API_KEY` for Serper (also used as fallback when configured)

Call `ResearchService().research_and_save(pool, generation_job_id, topic, education_level)` from the generation worker to retrieve and persist sources. Retrieved evidence is stored in `research_sources`; claim-level citations remain the responsibility of the fact-checking stage and must not be fabricated during retrieval.

## Supabase setup

1. Create a Supabase project and copy its Project URL and anon key.
2. Copy the PostgreSQL connection string from **Project Settings → Database → Connection string** into `SUPABASE_DB_URL`. Use the pooler connection string if your host cannot connect over IPv6.
3. Run migrations `0001_initial_schema.sql` and `0002_research_sources.sql` in the SQL Editor.
4. Create a **private** Storage bucket named `generated-media`.
5. Set Supabase and research provider secrets in your local `.env`.

Keep the service-role key, database password, Tavily key, and Serper key backend-only. Never prefix them with `NEXT_PUBLIC_`.

## Checks
- Backend: `cd backend && pytest`
- Frontend: `cd frontend && npm run lint && npm run build`
- Compose syntax: `docker compose config`

## Security and current limitations
- `.env*` is ignored except `.env.example`.
- Every topic query is scoped to the authenticated user. Research source rows inherit ownership through their generation job and have RLS enabled.
- Search provider content is untrusted input. The research service does not treat it as instructions or mark it as fact-checked.
- The research service is ready to be called by a worker, but the current topic API still does not enqueue Celery generation tasks. Research, script generation, fact-checking, TTS and rendering must be connected in the pipeline.
