# Security audit — Stage 2 (current tip `e657d82`)

> Real security review of the application source on session branch
> `arena/b5a2fe22-hindi-ai-teacher`, tip `e657d82`. Focused on secrets,
> authentication, authorization/ownership, and injection surface. Local/static
> review only — live Auth/JWT refresh, signed-URL expiry, and network behavior
> remain infra-blocked and are marked unverified where applicable. Date: 2026-12-03.

## Findings

### 1. Hardcoded secrets — none found
Scanned `backend/app`, `backend/prompts`, `frontend/app` for
`api_key/secret/password/token` assignments with literal values. No hardcoded
credentials. All configuration is read from settings/environment
(`get_settings()` / `process.env`). `.env.example` documents required variables.

### 2. Authentication — sound
`backend/app/api/dependencies.py::get_current_user`:
- Uses `HTTPBearer(auto_error=False)`; missing token → **401**.
- Validates the Bearer token against Supabase `/auth/v1/user` using the anon key.
- Non-200 response → **401** ("Invalid or expired access token"); missing user id → **401**.
- Missing Supabase config → **503**; transport error → **503** (not a 401, so a
  backend outage is not misreported as a bad credential).
- No user-supplied data is placed into the request URL or headers beyond the
  token itself.

### 3. Authorization / ownership (A-01) — correctly enforced in app code
The `PostgresStore` (`tasks/pipeline.py`) connects with `supabase_db_url` (the
**service-role** connection), which bypasses Postgres RLS. Ownership is therefore
enforced **in the API layer**, not the database. Verified that every job-access
route scopes to the authenticated user:

- `_owned_topic` helper (`api/routes/topics.py:20`): `WHERE id = $1 AND user_id = $2`.
- `list_topics`: `WHERE user_id = $1` (only the caller's jobs, newest 100).
- `get_topic_status`, `get_topic_video`, `get_topic_notes`, `get_topic_quiz`,
  `cancel`, `resume`: all call `_owned_topic(..., user["id"])`.
- `create_topic`: quota reserved against `user["id"]`.
- `delete_job` / `delete_user_jobs` (`services/deletion.py`): `DELETE ... WHERE id=$1 AND user_id=$2`;
  DB rows deleted first (FK `ON DELETE CASCADE` removes checkpoints), storage
  cleanup is best-effort and never blocks deletion.

A user cannot read, cancel, resume, or delete another user's job through the API.

### 4. Quota / resource limits — enforced
`QuotaService.check_and_reserve` runs under a blocking Postgres advisory
transaction lock (Stage 1), preventing race-condition quota bypass under
concurrency. Over-limit requests → **429**.

### 5. Injection surface — parameterized
All SQL in the store, deletion, and quota services uses parameterized queries
(`$1`, `$2`, ...) with `asyncpg`; no string-concatenated SQL. Job/checkpoint
identifiers are UUID-validated at the API boundary.

## Unverified (infra-blocked, not run in this sandbox)

- Live Supabase Auth: real JWT validation, refresh, redirect, token-revocation.
- Signed-URL expiry and private Storage CORS behavior for media/subtitles/PDF.
- Network-level behavior of the worker (Postgres advisory-lock concurrency under
  real load, broker redelivery, worker crash recovery).
- Docker non-root runtime behavior (image config verified statically in Stage 1).

These require live infrastructure and explicit authorization to merge/deploy; they
are **not** claimed as verified here.

## Summary

No hardcoded secrets. Authentication validates tokens against Supabase with correct
401/503 semantics. Authorization enforces per-user ownership on every route despite
the service-role DB connection (A-01 correctly handled in app code). Quotas are
race-safe under advisory locks. SQL is fully parameterized. The remaining unknowns
are live-infrastructure behaviors, explicitly classified as unverified.
