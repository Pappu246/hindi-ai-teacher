# Topic API

All `/api/topics` endpoints require `Authorization: Bearer <Supabase student access token>`. Every job read/mutation is owner-scoped; another student's ID returns 404. Browser requests stay same-origin; Next.js proxies to `INTERNAL_API_BASE_URL` on the server. Health and OpenAPI remain public.

## Create

`POST /api/topics` → 202

```json
{"topic":"Binary Search","education_level":"graduation","language_mode":"hi-en"}
```

Levels: `class_6_8`, `class_9_10`, `class_11_12`, `graduation`. The selected level drives Hindi/Hinglish teaching policy. `language_mode` remains a compatibility field; it does not override the mandatory class-wise policy. No duration parameter is accepted or required. A durable queued row is created, then Celery publication is attempted; the dispatcher recovers broker publication failures. Response contains ID, original topic/level/language, status and creation time.

## Status and coverage

`GET /api/topics/{id}/status`

Returns original fields plus:

- `progress`: actual stage counters (`total_subtopics`, `completed_subtopics`, `current_subtopic`, TTS `scene`/`part`, `rendered_scenes`/`total_scenes`), available content estimate and intermediate `coverage`. Not all counters exist in all stages. On resume counters may legitimately move backwards.
- `topic_plan`: persisted structured scope and objective plan when available.
- `coverage_report`: final delivery report, null until successful finalization. Interim/failed reports are under `progress.coverage`.
- `duration_seconds`: measured final artifact duration, null until delivery.
- `citations`: final verified source metadata; empty until completed.

Coverage reports include total, covered, partially covered and missing subtopic IDs, unsupported/excluded material, claim citation coverage ratio, final duration, `complete` and `render_validated`. A pre-render complete content report does not imply delivered video; both delivery status and final rendered validation matter.

States: `queued`, `planning`, `researching`, `drafting`, `verifying`, `tts`, `rendering`, `validating`, `retrying`, `needs_review`, `failed`, `cancelled`, `completed`. Research/drafting/verifying repeat per subtopic; there is no fabricated monotonic percentage.

## Delivery (409 before completed)

- `GET /{id}/video`: signed `video_url`, stored `subtitles_path` (SRT), signed `subtitles_url` (WebVTT, suitable for browser `<track>`).
- `GET /{id}/notes`: full `notes` text and signed `pdf_notes_url`.
- `GET /{id}/quiz`: `questions`, exactly three question/answer/explanation objects. Malformed question count returns 424.

Signed URLs expire according to storage service configuration; re-fetch the delivery endpoint for a fresh URL. Cross-origin subtitle tracks require bucket CORS appropriate for your frontend origin. The MP4 also has burned-in captions.

## Recovery

- `POST /{id}/cancel` → 202: cooperatively stop at the next checkpoint/stage boundary. A current provider request or scene render may finish first. Completed deliveries are not cancelled.
- `POST /{id}/resume` → 202: only failed, needs-review or cancelled jobs. It queues the same immutable topic/plan with retained successful assets. Review failures clear only the current failed subtopic's research/scripts. A still-stopping worker returns 409; retry later. A beat scheduler must be running to publish resumed queued jobs.

There is no endpoint for a user to force completion, bypass citations, or mutate a verified plan. Curriculum/scope review editing and additional research evidence submission are future work; review `.env`/provider errors before resuming repeated failures.
