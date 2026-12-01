# API

Base URL: `http://localhost:8000`.

## Implemented
`GET /health` returns `{ "status": "ok", "service": "Hindi AI Teacher API" }`.

## Planned
- `POST /api/v1/generations`: validate one topic + education level, create job, enqueue processing; return 202 with job ID.
- `GET /api/v1/generations/{job_id}`: return authenticated user's job status.
- `GET /api/v1/generations/{job_id}/result`: return video, subtitle, notes PDF, three revision questions, and citations.

User-specific routes must validate Supabase JWTs, enforce ownership, return structured errors, and add rate limits/idempotency before public launch.
