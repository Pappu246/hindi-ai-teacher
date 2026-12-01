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
- `docker-compose.yml`: frontend, API, Redis

## Quick start
1. Copy `.env.example` to `.env` and fill values as needed.
2. Run `docker compose up --build`.
3. Frontend: http://localhost:3000 | API docs: http://localhost:8000/docs | Health: http://localhost:8000/health

Backend without Docker: `cd backend && python -m venv .venv && pip install -r requirements.txt && uvicorn app.main:app --reload`.
Frontend without Docker: `cd frontend && npm install && npm run dev`.

## Supabase
Create a Supabase project, run `supabase/migrations/0001_initial_schema.sql` in SQL Editor, and create a private `generated-media` Storage bucket. Keep the service-role key backend-only; never prefix it with `NEXT_PUBLIC_`.

## Checks
- Backend: `cd backend && pytest`
- Frontend: `cd frontend && npm run lint && npm run build`

## Frontend UI

The student dashboard provides topic, class, subject, language, and duration selectors, plus generation progress, video, notes, revision-question, and source sections. See [Frontend UI](docs/frontend-ui.md). The current progress indicator and result areas are explicitly demo/placeholder UI; generation API integration is pending.

## Security
`.env*` is ignored except `.env.example`. Use RLS for all user-owned rows, private storage and signed URLs, server-side provider keys, input validation, and rate limits before public launch.

This is a foundation scaffold: full research, generation, verification, TTS, and rendering integrations are planned, not yet implemented. See `docs/`.
