# Student dashboard

The Next.js dashboard now uses authenticated `/api/topics` requests, not simulated timer progress. Students enter a topic and select an education level; no duration control exists. Supabase email-link authentication supplies the access token; server-only keys never enter the browser.

Actual stored stages/counters show planning, research, identified/completed subtopics, script generation, fact checking, scene/chunk TTS, rendered scenes and final coverage. There is no guessed percentage; only delivered completed jobs show 100%. Intermediate content completeness is distinct from rendered/delivered completeness.

Final output includes measured duration, video, Hindi WebVTT track (plus burned-in captions), full notes text/download, PDF, exactly three revision questions and source links. Empty/error states do not pretend artifacts exist. Cancel/resume actions use owner-scoped endpoints. Refresh delivery URLs through the API if a signed link expires.

Next.js rewrites `/api/topics/:path*` to server-only `INTERNAL_API_BASE_URL`. Browser code never calls another service on localhost. Set public Supabase URL/anon key at frontend build time (Docker arguments included), configure Auth redirects and Storage CORS for the real origin. Only public anon values belong in `NEXT_PUBLIC_*`. A missing configuration shows sign-in/configuration messaging, not fake generation.

Full browser interaction with live Auth/Storage still requires a staging acceptance test. The frontend has passed lint, TypeScript checking and production build; these checks alone do not prove live authentication or playback.
