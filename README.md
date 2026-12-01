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

Configure:
- `RESEARCH_PROVIDER=tavily` or `serper`
- `TAVILY_API_KEY` for Tavily
- `SERPER_API_KEY` for Serper (also used as fallback when configured)

Call `ResearchService().research_and_save(pool, generation_job_id, topic, education_level)` from the generation worker to retrieve and persist sources. Retrieved evidence is stored in `research_sources`; claim-level citations remain the responsibility of the fact-checking stage and must not be fabricated during retrieval.

## Hindi teacher script generation

The backend service `app.services.content.ContentGenerationService` converts a topic and retrieved evidence records into a validated scene-wise JSON script. It applies the fixed class-wise language policy, requires citation IDs on every scene, rejects IDs not present in the supplied evidence set, and returns source metadata copied from the evidence records rather than trusting model-generated URLs. The output contains 3–12 scenes, a 180–300 second duration, slide text, visual directions, and exactly three revision questions.

Configure `CONTENT_PROVIDER=openai`, `OPENAI_API_KEY`, `OPENAI_BASE_URL` (default OpenAI API base), and `CONTENT_MODEL` (default `gpt-4.1-mini`). The current adapter supports OpenAI only; the provider setting deliberately rejects unsupported values rather than silently routing to another vendor.

Example worker-side call:

```python
script = await ContentGenerationService().generate_script(
    topic=job.topic,
    education_level=job.education_level,
    evidence_sources=research_records,  # each record needs a stable source_id
)
```

The service does not yet enqueue or persist generated scripts. Celery orchestration, claim-level fact-checking, and pipeline wiring remain separate implementation steps. See [docs/content-generation.md](docs/content-generation.md).

## Claim-level fact-checking

`FactCheckingService.verify_script(script, evidence_sources)` performs two stages: atomic claim extraction with exact narration spans, then per-claim verification against retrieved evidence. It returns `Supported`, `Unsupported`, or `Needs More Evidence`, checks source IDs and source-specific evidence excerpts, and removes unsupported and unverified claims from the publishable narration. Needs More Evidence claims remain in the report but are withheld from the output script.

Call `verify_and_save(pool, generation_job_id, script, evidence_sources)` to persist the report and filtered script. Apply `supabase/migrations/0003_fact_check_results.sql`. See [docs/fact-checking.md](docs/fact-checking.md). This is LLM-assisted verification, not a guarantee of truth; semantic review and independent source checks remain important.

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
2. Copy the PostgreSQL connection string from **Project Settings → Database → Connection string** into `SUPABASE_DB_URL`. Use the pooler connection string if your host cannot connect over IPv6.
3. Run migrations `0001_initial_schema.sql`, `0002_research_sources.sql`, and `0003_fact_check_results.sql` in the SQL Editor.
4. Create a **private** Storage bucket named `generated-media`.
5. Set Supabase, research provider, content generation and Sarvam secrets in your local `.env`.

Keep the service-role key, database password, Tavily key, Serper key, OpenAI key and Sarvam key backend-only. Never prefix them with `NEXT_PUBLIC_`.

## Checks
- Backend: `cd backend && pytest`
- Frontend: `cd frontend && npm run lint && npm run build`
- Compose syntax: `docker compose config`

## Security and current limitations
- `.env*` is ignored except `.env.example`.
- Every topic query is scoped to the authenticated user. Research source rows inherit ownership through their generation job and have RLS enabled.
- Search provider content is untrusted input. The research service does not treat it as instructions or mark it as fact-checked.
- The research service is ready to be called by a worker, but the current topic API still does not enqueue Celery generation tasks. Research, script generation, fact-checking, TTS and rendering must be connected in the pipeline.


## Video assembly (Remotion + FFmpeg)

The Python VideoAssemblyService creates one Remotion slide per verified script scene, synchronizes each scene with its downloaded Sarvam audio using measured audio duration, overlays Hindi sentence-level subtitles, applies fade transitions, and exports a final H.264/AAC MP4 with FFmpeg. Optional licensed background music is mixed at low volume.

The dedicated backend/VideoWorker.Dockerfile installs Node.js 22, Chromium, FFmpeg, ffprobe, and Noto Devanagari fonts; the FastAPI image stays lightweight. The Remotion project is in backend/video_renderer/. Worker concurrency defaults to one render at a time and is configurable with VIDEO_WORKER_CONCURRENCY.

Queue a render after the fact-checking and TTS stages:

~~~python
from app.tasks.video import enqueue_video_assembly

task_id = enqueue_video_assembly(
    generation_job_id=str(job.id),
    script=verified_script,
    audio_assets=audio_assets,
    background_music_path=None,  # optional private path under {job.id}/music/
)
~~~

The Celery task runs via Redis and stores:
- {job_id}/video/final.mp4
- {job_id}/subtitles/subtitles.hi.srt

The worker updates generation_jobs.video_path, subtitles_path, and status. Subtitles are burned into the MP4 and provided as an SRT sidecar. Their sentence timings are estimated from text length and measured scene audio duration; word-level forced alignment is not implemented. The current visuals are scene-specific vector/card slides derived from the script's title, on-screen text, and visual description; external generated images are not included. See docs/video-assembly.md.



## Ten-topic E2E acceptance testing

The ten-topic acceptance matrix and offline validators live in `backend/tests/e2e/`.
It covers Photosynthesis, Newton's Laws, Quadratic Equations, Linear Regression,
Overfitting, DBMS Normalization, OOP Concepts, Indian Constitution Basics,
Time and Work, and Human Digestive System.

Run the offline contract suite:

```bash
cd backend
pip install -r requirements.txt
pytest tests/e2e -q
```

The suite validates class-level policies, three research query angles, script
schema and duration, expected concept coverage, citation IDs, fact-check filtering,
audio segment coverage, SRT timing, MP4 metadata (when ffprobe is installed),
and PDF file signatures. GitHub Actions runs these acceptance tests for relevant
pull requests.

**Important limitation:** these are offline acceptance-contract tests, not a
provider-backed end-to-end generation run. The Research -> Content -> Fact-check
-> TTS -> Video stages are not yet connected by one generation orchestrator, and
the notes/PDF generator is not yet implemented. Do not report a topic as E2E
passed until a real job has produced and passed validation for every required
artifact. See `backend/tests/e2e/README.md` for the manifest contract and scope.
