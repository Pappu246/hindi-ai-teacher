# FastAPI

Base URL: `http://localhost:8000`. Interactive API docs: `/docs`.

All topic routes require a Supabase Auth access token:
`Authorization: Bearer <access_token>`. The API validates the token against Supabase Auth and scopes every database query to the authenticated user's ID.

## Endpoints

### `POST /api/topics`

Creates a queued generation job and returns HTTP 202.

Request:
```json
{
  "topic": "Photosynthesis",
  "education_level": "class_9_10",
  "language_mode": "hi-en"
}
```

Allowed education levels: `class_6_8`, `class_9_10`, `class_11_12`, `graduation`.
Allowed language modes: `hi-en`, `hi`, `hinglish`.

### `GET /api/topics/{id}/status`

Returns the current generation status, timestamps and failure message.

### `GET /api/topics/{id}/video`

Returns a short-lived signed URL for the private video artifact after the job completes. Returns 409 while processing.

### `GET /api/topics/{id}/notes`

Returns the notes text and a short-lived signed URL for the PDF notes after completion.

### `GET /api/topics/{id}/quiz`

Returns exactly three revision questions after completion. If the generation job does not contain exactly three questions, the API returns 424 rather than silently returning an invalid quiz.

## Error behavior

- `401`: missing, invalid or expired Supabase access token
- `404`: topic/artifact not found (including topics owned by another user)
- `409`: requested result is not ready
- `424`: quiz payload does not contain exactly three questions
- `503`: Supabase Auth or PostgreSQL is not configured/available
- `502`: Supabase Storage could not create a signed URL

## PostgreSQL

The API connects directly to Supabase PostgreSQL using asyncpg and `SUPABASE_DB_URL`. Apply `supabase/migrations/0001_initial_schema.sql` before using topic routes. Use the Supabase pooler connection string for hosted deployments where direct IPv6 connectivity is unavailable.

The current endpoints create and read generation jobs. They do not yet enqueue Celery work; the worker integration is a separate feature.
