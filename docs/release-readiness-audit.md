# Hindi AI Teacher — Independent Release-Readiness Audit

**Audit date:** 2026-12-01 UTC
**Release decision: FAIL — not ready for release.** Passing contract tests do not establish a complete, factually correct, securely delivered educational lesson.

Status meanings: **PASS** = verified within the stated boundary; **FAIL** = a defect/failed criterion was reproduced; **BLOCKED** = a required prerequisite is unavailable; **NOT TESTED** = no verification was performed. A PASS for a mock or synthetic artifact is never a PASS for live educational E2E.

## Executive summary

- **PASS:** existing backend suite: **118 passed**, one TestClient deprecation warning, after installing test fonts. Frontend lint/type/build and three Remotion composition-math contracts pass.
- **FAIL:** configured Chromium is ignored during composition selection; cross-origin WebVTT fails in the browser; actual PDF rendering loses Hindi content; real HTTP timeout exception chains bypass task retries; stale rendered-object checkpoints cannot recover automatically.
- **FAIL:** adversarial scope, depth, repetition, incorrect-definition and incorrect-formula challenges expose dependence on model verdicts without independent educational/entailment proof. Several finding IDs share this underlying trust boundary; they are not twelve unrelated root causes.
- **FAIL:** renderer dependency audit reports eight affected high-severity package entries, deriving from a Zod memory-exhaustion advisory. Exploitability in this application is NOT TESTED.
- **PASS, narrowly:** mocked 1/15/33/55-minute orchestration contracts; real 60-minute **160×90, 1 fps black-video/sine-tone** FFmpeg encoding/decoding; an audit-only two-second 1080p Remotion control render with an explicitly selected browser.
- **BLOCKED:** real DBMS Normalization generation, staging migrations/RLS/Storage tests, real broker/worker recovery, provider speech and factual educational artifact review.

No application fixes, migrations, deployments, merges, force pushes, credential changes or provider generation were performed. PR #10 remains open and draft. This audit adds only documentation, reproduction harnesses and small diagnostic evidence. Session branch restrictions prevent creating the separate audit-fix branch requested for code fixes; no fixes were silently folded into PR #10.

## 1. Repository and branch audit

| Check | Status | Evidence |
| --- | --- | --- |
| Current branch | PASS | `arena/c4d7f561-hindi-ai-teacher` |
| Local Git HEAD matches reported implementation commit | FAIL | Local HEAD is `766e6f2f842bb8db3d93d929cc243b9e705b4010`, not `3d1cb92` |
| Working source matches PR #10 | PASS | All **96 PR-tracked files** matched Git blob hashes at audit start. They were compared again after tooling; generated `next-env.d.ts` was returned to its original PR content. The final comparison again matched all 96 files; there are no net changes to those application files |
| Working tree initially clean | FAIL | At entry, README/.gitignore were modified and the implementation directories were untracked relative to initial HEAD. This pre-existing snapshot state was preserved, not reset/stashed/overwritten |
| Remote PR provenance | PASS | PR #10 head is `3d1cb92d7eec5156a28faf53d56637aca841e0da`, base `feature/e2e-testing`, head branch is the current Arena branch |
| New audit files covered by GitHub CI | NOT TESTED | Audit files are workspace additions, not pushed commits; old PR checks do not cover them |

Therefore all local runtime results below refer to the **PR-equivalent working source snapshot**, not an assertion that local committed HEAD contains the implementation. Remote branches were fetched for inspection only. No branch was switched or created and no Git history was rewritten.

## 2. PR dependency and complete-diff audit

All ten PR metadata records and complete diffs were fetched. PR #10's full diff is roughly 679,000 characters, including lockfiles and the preserved prerequisite snapshot. Its upgrade-only tree comparison against PR #9 changes 58 paths and deletes **zero** prerequisite paths.

| PR | Base | Head | Head SHA | State |
| --- | --- | --- | --- | --- |
| 1 | main | feature/project-setup | dafc6c2 | OPEN |
| 2 | feature/project-setup | feature/frontend-ui | efd4f0a | OPEN |
| 3 | feature/frontend-ui | feature/backend-setup | a8d851c | OPEN |
| 4 | feature/backend-setup | feature/research-layer | 5280e58 | OPEN |
| 5 | feature/research-layer | feature/content-generation | 813490f | OPEN |
| 6 | feature/content-generation | feature/fact-checking | e16c27c | OPEN |
| 7 | feature/fact-checking | feature/hindi-tts | afa9f65 | OPEN |
| 8 | feature/hindi-tts | feature/video-assembly | 4b7dad9 | OPEN |
| 9 | feature/video-assembly | feature/e2e-testing | a03efe8 | OPEN |
| 10 | feature/e2e-testing | arena/c4d7f561-hindi-ai-teacher | 3d1cb92 | OPEN, draft |

**PASS:** no prerequisite service or migration path was accidentally omitted/deleted in the PR #9→#10 tree comparison. This does not establish behavioral equivalence for intentionally modified modules; those are tested separately below. PR #10 copied, rather than merged, the stack into an initial-main ancestry. Consequently its GitHub merge-base diff includes prerequisite implementation. Review upgrade-only source with:

```bash
git diff a03efe86aadceb0b076372684ee5863714e21037 3d1cb92d7eec5156a28faf53d56637aca841e0da
```

**PASS:** imports and service/schema interfaces exercised by the existing tests load. No missing runtime module was found in that test boundary. **NOT TESTED:** complete Docker image build or every provider response shape.

Duplication/integration findings:

- Root `prompts/` and packaged `backend/prompts/` are duplicate copies; a test currently checks equality. They are not independent verification sources.
- `ResearchService.research_and_save` and `FactCheckingService.verify_and_save` are not the integrated pipeline's persistence path. Their underlying `search`/`verify_script` methods are invoked, while evidence/reports are persisted in pipeline checkpoints instead of mirrored legacy tables.
- The legacy `assemble_video` task is registered but is not used by topic submission. It now returns rendered artifacts, not gated completed delivery.
- Reusable HTTP/model wrappers are duplicated across services. Retry behavior must be tested using real exception chains, not only hand-constructed exceptions (R11).

## 3. Pipeline invocation, contracts and recovery

A source trace is a PASS for wiring only; it is not proof of a live successful invocation.

| Stage | Actual invocation and data path | Source/mock verification | Staging/runtime result |
| --- | --- | --- | --- |
| Student input | `page.tsx.generate` → POST `/api/topics`; `TopicCreate` validates level/topic | PASS: browser fixture submits topic and graduation level | BLOCKED: real student session unavailable |
| Authentication | Supabase SSR browser session → Bearer header → `get_current_user` calls `/auth/v1/user` | PASS: actual API rejects missing Bearer with HTTP 401 | BLOCKED: real Auth/JWT/refresh/redirect checks |
| Queue intent | `create_topic` inserts queued row, calls `generate_topic.delay` through `asyncio.to_thread`; beat redispatches queued/stale rows | PASS: source trace | BLOCKED: no real DB/Redis |
| Task ownership | `execute` obtains session advisory lock, loads job, constructs `PostgresStore` | PASS: registry and mocked duplicate-lock test | BLOCKED: session loss/redelivery/races |
| Scope/subtopics | `Pipeline.run` → `CoverageService.plan` → OpenAI-compatible JSON → `TopicPlan` | PASS: schemas/imports; FAIL: omitted original requirements can pass (R03) | BLOCKED: real scope generation |
| Research | Per-subtopic queries → `ResearchService.search`; accepts trust score 1 only | PASS: connected, not an unused service | BLOCKED: actual retrieval/trust/content review |
| Evidence | Stable URL-derived IDs and full returned metadata in research checkpoints | PASS: source/checkpoint trace | BLOCKED: actual persistence and source authenticity |
| Content | `generate_script(topic, level, evidence, scope=...)` → `GeneratedScript` | PASS: schema/citation/policy tests | BLOCKED: real detailed DBMS script |
| Fact checking | `verify_script` for narration and visible/quiz surfaces → span delivery gate | PASS: invalid-ID/excerpt/unsupported status rejection; FAIL: incorrect supported verdicts and nonfactual spans (R05–R07) | BLOCKED: real entailment quality |
| Semantic coverage | `CoverageService.assess` → `validate_assessments`; two targeted attempts with feedback | PASS: explicit partial/missing detection; FAIL: shallow/repeated unrelated spans accepted (R02/R04) | BLOCKED: actual teaching review |
| TTS | `synthesize_script(..., checkpoint=self)` → bounded chunks → Sarvam → private upload | PASS: long-text/chunk retry mocks | BLOCKED: voice, real API limits/audio continuity |
| Subtitles | `build_subtitle_cues` and `cues_to_srt`; WebVTT and burned-in cue props | PASS: synthetic full-text timelines; FAIL: browser cross-origin VTT (R09) | NOT TESTED: spoken Hindi alignment |
| Remotion | `assemble_and_store` → `_render_remotion` → `render.mjs` | FAIL: configured browser ignored in selection (R01) | PASS only for audit-only explicit-browser control, not product entry point |
| FFmpeg | Scene audio normalization/measurement, concat manifest, finishing, final AV/duration checks | PASS: synthetic 60-minute probe/decode and stream gate | NOT TESTED: full long 1080p product assembly |
| Rendered coverage | Final returned scene IDs compared with required sections | PASS: existing missing-rendered-scene unit test | NOT TESTED: actual DBMS scene content |
| PDF notes | `NotesService.generate` → `full_notes` → `write_pdf` → private upload | FAIL: real local mixed-language PDF content loss (R10) | BLOCKED: real Storage delivery |
| Final delivery | `PostgresStore.complete` atomically updates paths/script/plan/notes/quiz/coverage, guarded by cancel flag | PASS: invocation trace and mocked gate tests | BLOCKED: actual transaction/ownership/signed URL checks |

PDF generation currently happens **after** rendered coverage validation. There is no post-PDF text/content fidelity comparison before completion; the glyph-availability check did not detect R10.

Persistence/recovery review:

- Successful operations use content-keyed checkpoint rows. Advisory locks prevent concurrent job execution when the DB session behaves as intended. **PASS in source/mocks; real DB restart behavior BLOCKED.**
- TTS chunks/render chunks have independent checkpoints. Mock replay avoids repeated provider calls. **PASS in mocks**, not proof of exactly-once external billing.
- Real timeout classification **FAILS** (R11). Hand-created timeout unit tests did not reproduce httpx's nested httpcore cause.
- Missing stored rendered chunks repeatedly fail without cache invalidation/re-render (**FAIL**, R08).
- No whole-lesson Celery hard/soft time limit is configured (**PASS**). Redis visibility timeout is 3600 seconds; it is a redelivery lease, not a lesson cap. Actual redelivery behavior is **BLOCKED**.
- Cancellation is cooperative between operations; at-least-once provider calls remain possible between provider success and checkpoint write. Hard worker-kill cleanup and restart tests are **NOT TESTED**.
- Error reports/logs exist, but distributed tracing, per-request provider latency/cost and full recovery observability are **NOT TESTED**. Generic persisted errors may need operator logs to diagnose provider/configuration failures.

## 4. Staging database and security

### Migration review

**PASS — parser/static boundary:** pglast parsed all migrations: 0001 (17 statements), 0002 (5), 0003 (5), 0004 (10). Parsing is not execution or Supabase compatibility proof.

Static review of 0004:

- Foreign key to jobs with ON DELETE CASCADE; checkpoint primary key `(generation_job_id, checkpoint_key)` also indexes its job prefix.
- Existing job status/user indexes remain. New status constraint covers the task states. Exact drop-constraint/policy names depend on the original migrations having run.
- Added progress/plan/coverage/final duration/VTT/cancel columns are consistent with API/worker SQL.
- Checkpoint RLS is enabled and anon/authenticated privileges revoked. Browser direct job writes are revoked and original insert/update policies dropped. API requires a server DB role with sufficient privileges and applies owner predicates itself.
- Workers require **direct/session-mode** PostgreSQL access for advisory locks, not transaction pooling.
- Storage bucket privacy/policies/CORS are operational prerequisites; migrations do not provision a complete secure Storage deployment.
- The migration is intended to run once via migration tracking, not as arbitrary repeatable SQL. Live partial-apply/rollback behavior, role grants/default privileges and query performance were **NOT TESTED**.

### Staging boundary

**BLOCKED:** Supabase `list_projects` returned three accessible projects, but none is user-designated as Hindi AI Teacher staging. One is active and two inactive; project names/status are not permission to assume a safe staging target. No project SQL, migrations, Auth settings, keys or Storage objects were read/changed. No secrets were retrieved from connectors.

**BLOCKED prerequisites:**

1. Explicit staging project/branch identifier and authorization to use it; confirmation it is not production.
2. Securely configured `SUPABASE_URL`, `SUPABASE_ANON_KEY`, server-only `SUPABASE_DB_URL` with session-capable connection and `SUPABASE_SERVICE_ROLE_KEY`; browser public URL/anon build values and a staging test student account.
3. Private `generated-media` bucket with reviewed policies/CORS, Auth redirect URLs and role/grant verification.
4. Actual Redis service/`REDIS_URL`, worker/scheduler environment, scratch storage and resource limits.
5. OpenAI-compatible, Tavily and/or Serper, and Sarvam credentials configured securely, plus approved spend ceiling/timeout/stop policy for the topic. No key values should be pasted into chat.
6. Worker network access to actual providers and staging services. This sandbox's outbound host allowlist does not include those provider hosts; a suitable approved staging runtime is needed even if credentials are provisioned.

### Security checks

| Check | Status | Boundary |
| --- | --- | --- |
| Missing Bearer submission | PASS | Real local FastAPI returns 401 |
| Cross-owner job access/path traversal | PASS | Existing deterministic tests, not live RLS |
| Anonymous/direct browser DB writes | BLOCKED | Migration reviewed but not applied/tested |
| Signed URL expiry/cross-student media access | BLOCKED | No real Storage project/roles |
| Frontend production dependency audit | PASS | `npm audit --omit=dev --json`: zero reported advisories |
| Renderer production dependency audit | FAIL | Eight high-severity affected package entries, R12 |
| Python vulnerability scan, penetration test, quotas/abuse tests | NOT TESTED | Version inventory is not a vulnerability scan |

No exploit is claimed merely from an npm advisory. The renderer result still requires security triage before release.

## 5. Real E2E — DBMS Normalization, B.Tech

**Real generation status: NOT TESTED. Execution is BLOCKED by the prerequisites above.** No actual educational video, Sarvam narration, researched script or provider-backed PDF was generated or inspected. Synthetic tone/video/PDF controls are clearly labelled and cannot satisfy this acceptance criterion.

Every required educational area remains **BLOCKED** for real content review:

1. Database Normalization
2. Functional Dependencies
3. Candidate Keys
4. 1NF
5. 2NF
6. 3NF
7. BCNF
8. Decomposition
9. Lossless Join
10. Dependency Preservation
11. Practical Database Examples

**PASS only for mocked orchestration:** an 11-subtopic DBMS-labelled fixture reaches mocked delivery, selects exactly three revision questions and reuses checkpoints on repeat. Its fact/coverage verdicts, TTS/video, persistence, storage and notes generation are mocked. It is deliberately **not teaching content** and says so. A model/fixture saying `complete` does not pass the educational review.

## 6. Long-video and resource results

| Probe | Status | Actual result and limitation |
| --- | --- | --- |
| Small mocked contract | PASS | 1 subtopic, 60 simulated seconds |
| Medium mocked contract | PASS | 6 subtopics, 900 simulated seconds |
| Large mocked contract | PASS | 11 subtopics, 1980 simulated seconds (33 minutes) |
| Undergraduate mocked contract | PASS | 11 subtopics, 3300 simulated seconds (55 minutes) |
| Mock idempotent replay | PASS | No additional fake-provider calls for all four sizes; exactly three questions each |
| Long Hindi text boundaries | PASS | Existing test splits repeated Hindi narration into >100 chunks, each ≤2500 chars; normalized narration/caption text retained |
| Synthetic FFmpeg 60-minute file | PASS | 3600.000 seconds; 3,627,724 bytes; audio and video streams; full decode succeeds; production duration/stream gate accepts |
| Resource probe | PASS, narrow | 160×90/1 fps black video + 8 kHz tone, about 4.275 s encode and 120,420 KiB child peak RSS in this run. NOT representative of 1080p Remotion/TTS; mock memory numbers measure Python orchestration metadata only |
| Full-hour subtitle timeline | PASS, narrow | 240 synthetic cues end at 3600 seconds; not spoken alignment |
| Two-second 1080p component control | PASS, narrow | Audit-only caller explicitly supplies browser to selection/render. Actual 1920×1080 MP4, audio/video streams, 2.005 s, full decode, sampled frame visually inspected |
| Unmodified product rendering | FAIL | R01; no successful product-entrypoint video artifact |
| Real TTS audio continuity/chunk joins | NOT TESTED | No speech output |
| Long 1080p Remotion, final chunk concat quality, transitions across real scenes | NOT TESTED | No representative long render |
| Real Storage upload/interrupt/resume | BLOCKED | Mock/stream source review only |
| Worker crash, Redis reconnect/redelivery, real cancellation/restart | BLOCKED | No live broker/DB/worker integration |

Genuine limits: current Sarvam adapter chunks at 2500 characters/request (provider/account validity not independently confirmed); provider context/output limits remain; media subprocess default timeout is 1800 seconds **per operation**, not per lesson; final assembly needs disk proportional to scene/final files; script/notes metadata remains in memory. Automatic context subdivision, remote retention, user budgets/quotas and missing-asset repair are not complete. **No new application duration cap was added.**

The local audit FFmpeg executable is an older static test binary, not the unbuilt worker image's FFmpeg version. This further limits performance conclusions.

## 7. Coverage and factual-accuracy challenges

Machine-readable observations: [release-evidence.json](audit/release-evidence.json). The challenge harness exits **1** when release criteria fail; these failures are not converted into passing tests or weakened assertions.

| Challenge | Status | What was actually demonstrated |
| --- | --- | --- |
| Missing planned subtopic | PASS | Report marks it missing/incomplete |
| Explicitly partial assessment | PASS | Report cannot complete when assessor marks partial |
| Scope omitted by planner | FAIL | Valid one-subtopic plan can report complete while ten audit-required areas are absent (R03) |
| Partial explanation labelled covered | FAIL | Candidate-key sentence accepted as proof of a worked lossless-join example (R02) |
| Repeated explanation | FAIL | Identical unrelated narration accepted for different required objectives (R04) |
| Unsupported verdict | PASS | Delivery rejects a claim explicitly labelled Unsupported |
| Invalid citation ID | PASS | Delivery rejects unknown source ID |
| Fabricated supporting excerpt | PASS | Delivery rejects text absent from source |
| Source attribution identity | PASS, narrow | Result metadata rebuilt from supplied source records; live publisher authenticity remains BLOCKED |
| Incorrect technical definition | FAIL | Controlled Supported verdict plus genuine but contradictory fixture excerpt passes all span checks (R05) |
| Formula error | FAIL | `2 + 2 = 5` is accepted with an excerpt saying `2 + 2 = 4` when the verifier labels it Supported (R06) |
| Valid greeting + verified fact | FAIL, availability | Nonfactual greeting is rejected despite extractor instructions to omit greetings (R07) |

R02–R06 use deliberately overconfident/incorrect model-response fixtures to test the trust boundary, **not** to claim a live model actually produced these errors. They prove the deterministic guards do not independently establish teaching semantics or entailment. Keyword matching is not used by the integrated gate, but model-labelled matching excerpts are still not independent correctness proof.

## 8. Hindi audio and subtitle quality

- **NOT TESTED:** natural Hindi/Hinglish voice, pronunciation, formula speech, pace, intelligibility and technical-term pronunciation. No provider speech exists to listen to.
- **PASS, narrow:** a sampled synthetic control frame displays Devanagari burned-in captions. A flow arrow rendered as a missing-glyph box in the audit browser's deliberately limited font environment; worker-image font availability is NOT TESTED, so this is not asserted as a production defect.
- **PASS, narrow:** complete synthetic subtitle text/timelines; SRT beyond two-digit hours is supported by the validator test.
- **FAIL:** external WebVTT track has `readyState=3` in a real Chromium browser even when the intercepted fixture supplies `Access-Control-Allow-Origin: *`. The product video element has `crossOrigin=null` (R09). Burned-in captions remain a separate path; this failure does not mean they disappeared.
- **NOT TESTED:** actual Hindi spoken synchronization. The algorithm remains character-weighted sentence timing, not forced alignment.

## 9. PDF quality

- **PASS:** a real four-page local audit PDF was generated with production `write_pdf`; extraction found first/last English section headers; rasterization succeeded. It is a font/pagination fixture, not DBMS notes acceptance.
- **FAIL — R10:** the source below loses the opening `हिंदी और` and damages spacing inside `शब्दों` after the Latin header. The glyph-availability gate accepts all input characters and the function returns successfully.

```text
AUDIT FIXTURE ONLY — NOT A GENERATED LESSON

हिंदी और English तकनीकी शब्दों का PDF परीक्षण।
```

Observed extraction:

```text
AUDIT FIXTURE ONLY — NOT A GENERATED LESSON
English तकनीकी शब्
दों का PDF परीक्षण।
```

The loss was also **visually confirmed**, not inferred solely from Unicode extraction. A one-paragraph control renders the Hindi, though extraction includes a control code; that control was not falsely classified as visual content loss. The reproduced failure is the multi-paragraph input.

![Actual rasterized PDF showing Hindi text loss](audit/evidence/pdf-content-loss.png)

Environment: fpdf2 **2.9.0**, uharfbuzz **0.57.0**, Noto Sans/Devanagari test fonts. Their hashes and installed versions are recorded in provenance evidence. The exact upstream/root cause is **NOT TESTED**; the application/dependency combination demonstrably loses content. Broad Python version ranges mean CI and future installs need not resolve identical versions.

- **NOT TESTED:** full researched lesson notes, rendered derivation/code/diagram fidelity and final signed PDF delivery. Current notes are the transcript/visible explanations plus attribution, not an independently validated textbook-quality document.

## 10. Frontend and user experience

The unmodified Next.js app was run with **ephemeral audit-only public placeholders**, not production credentials. Playwright supplied a synthetic session cookie and intercepted Auth/topic/delivery responses. No real student session or provider request was used. Audit servers were stopped afterward; environment files/settings were not changed.

**PASS within this mocked boundary:** topic and graduation selection/submission; real API-response polling; no premature 100%; failed-stage text; cancel/resume buttons; job permalink recovery; coverage/citation fields; three revision questions; local synthetic MP4 playback; notes display and PDF signature; 390 px viewport has no horizontal overflow; no uncaught page errors.

The polling timer requests status; it does not generate synthetic progress in product code. Fake responses exist **only in the audit harness**, not the student workflow.

**FAIL:** cross-origin subtitle track (R09). **BLOCKED:** real sign-in/refresh/redirect, true job persistence and signed artifact expiry/access. Citation href was verified, but actual research-source availability/access was **NOT TESTED**. Responsive geometry is not a complete visual/accessibility audit; keyboard/screen-reader, tablet and cross-browser coverage are **NOT TESTED**.

## 11. Automated tests, commands and CI

Commands were run from the repository root unless noted. Font paths refer to ignored local audit fixtures.

| Command | Actual result |
| --- | --- |
| `python -m venv .venv && .venv/bin/pip install -r backend/requirements.txt` | Installed; no provider calls |
| `cd backend && ../.venv/bin/pytest -q` | Initially **117 passed, 1 skipped**, font-dependent Hindi PDF test unavailable |
| `PDF_DEVANAGARI_FONT="$PWD/.cache/fonts/NotoSansDevanagari-Regular.ttf" PDF_LATIN_FONT="$PWD/.cache/fonts/NotoSans-Regular.ttf" .venv/bin/pytest -q -c backend/pytest.ini backend/tests` | **118 passed**, one existing TestClient/httpx deprecation warning; no skipped tests |
| `cd frontend && npm ci --no-audit --no-fund && npm run lint && npx tsc --noEmit && npm run build` | PASS |
| `cd backend/video_renderer && npm ci --no-audit --no-fund && npm run test:contract` | PASS: **3** dynamic composition contracts, no rendering in that test |
| pglast `parse_sql` on migrations 0001–0004 | PASS parsing only; no SQL applied |
| `.venv/bin/python docs/audit/reproduce_release_findings.py --output docs/audit/release-evidence.json` | **Exit 1**, expected audit outcome: eight FAIL observations (R02–R08 and R11), seven safeguard PASS observations, four mocked-size PASS observations |
| `node docs/audit/renderer_entrypoint_audit.mjs` | **Exit 1**, R01; usable Chromium confirmed, product attempts disallowed-host download |
| `node docs/audit/control_render.mjs` with audit browser environment | PASS only for explicit-browser synthetic component control; not the product entrypoint |
| `node docs/audit/browser_audit.mjs` | **Exit 1**, R09; six other browser-fixture checks pass |
| `PATH="$PWD/.cache/audit-bin:$PATH" PDF_DEVANAGARI_FONT=... PDF_LATIN_FONT=... .venv/bin/python docs/audit/media_pdf_audit.py` | **Exit 1** for PDF R10; synthetic 60-minute media/decode/subtitle checks pass |
| `cd frontend && npm audit --omit=dev --json` | Exit 0; zero advisories reported |
| `cd backend/video_renderer && npm audit --omit=dev --json` | **Exit 1**; eight high-severity affected entries |
| Local FastAPI health / unauthenticated submission | HTTP **200 / 401** respectively |
| `gh run rerun 46664831370` | **Rejected, exit 1**: “cannot be rerun; its workflow file may be broken.” Root cause NOT TESTED; no force push used to manufacture a new run |

**PASS — existing remote CI evidence:** [run 46664831370](https://github.com/Pappu246/hindi-ai-teacher/actions/runs/46664831370) reports SUCCESS for `backend-contracts` and `frontend-and-renderer`. The Actions run API confirms `head_sha=3d1cb92d7eec5156a28faf53d56637aca841e0da`, push event, attempt 1. These checks correspond to PR #10's remote head, **not** local initial HEAD or new audit files. Fresh CI rerun is **BLOCKED** by the rejection above. No new successful remote CI execution is claimed.

The existing suite largely mocks external services. It did not catch the browser subtitle, PDF visual-fidelity, real exception-chain or actual renderer-entrypoint failures reproduced here. No assertions were relaxed or application tests changed.

## 12. Critical findings and known limitations

| ID | Status / priority | Reproduced finding | Recommended follow-up, not applied here |
| --- | --- | --- | --- |
| R01 | FAIL / High | CHROME_BIN omitted from `selectComposition` in render.mjs:14–18, while supplied to renderMedia | Pass the same verified browser configuration to both calls; offline image smoke test |
| R02 | FAIL / High | Objective depth accepted from unrelated supported span | Independent reviewed objective evidence/teaching rubric and negative acceptance fixtures; do not equate excerpt existence with coverage |
| R03 | FAIL / High | Omitted original requirements invisible to final completeness report | Persist approved original-scope/curriculum requirements and compare plan/content/delivery against them |
| R04 | FAIL / Medium | Repeated shallow explanation counts for distinct objectives | Cross-section semantic repetition and distinct objective-proof checks |
| R05 | FAIL / High | Incorrect technical definition accepted if model mislabels evidence | Conservative entailment/evidence review and independent technical acceptance; no truth guarantee from a second LLM alone |
| R06 | FAIL / High | Obvious formula error accepted with contradictory evidence | Deterministic checks where feasible, checked derivations/examples and human technical review |
| R07 | FAIL / Medium | Greeting/heading/question spans can permanently fail full-text claim gate | Explicit conservative factual/nonfactual span contract; keep omission tests intact |
| R08 | FAIL / High | Missing remote render object remains a successful DB checkpoint; two resume attempts perform zero re-renders | Validate artifact existence/integrity, invalidate only stale stage/descendants, test restart with deleted objects |
| R09 | FAIL / Medium | Browser cross-origin VTT fails despite CORS response | Set appropriate video crossOrigin behavior before sources or serve captions same-origin; verify real bucket CORS |
| R10 | FAIL / High | Hindi PDF content disappears after Latin paragraph; success returned | Reproduce/pin compatible shaping/font/dependency combination and add rendered/text fidelity regression tests |
| R11 | FAIL / High | Real `httpx.ReadTimeout → httpcore.ReadTimeout` cause chain calls mark_failed, not retry | Classify transient exceptions across the chain rather than checking only deepest cause; keep real loopback regression |
| R12 | FAIL / High, triage required | npm reports eight high-severity affected renderer dependency entries | Review Zod [GHSA-mrhx-c7xc-m3w5](https://github.com/advisories/GHSA-mrhx-c7xc-m3w5); align compatible Remotion updates/lockfile and re-test. Do not run blind `npm audit fix` |

R12 root advisory: “Zod can exhaust memory while validating oversized constrained collections”, reported range `<4.6.6`; affected entries include Zod and seven Remotion packages. npm suggests a Remotion bundler update; the proposed update's correctness/exploit mitigation in this app is **NOT TESTED**. No dependency changes were made.

Other known limitations: no per-user cost/rate admission controls, no automatic remote job-aware garbage collection, approximate subtitle alignment, basic flow-box visuals instead of validated arbitrary diagrams/code layouts, no recursive context splitting, memory-resident metadata/notes, disk-proportional final assembly, external at-least-once charging boundaries and cooperative cancellation. Complete load/security/deployment testing remains **NOT TESTED**.

## 13. Release blockers and acceptance decision

**FAIL:** do not promote PR #10 to a production-ready release based on the current evidence. Keep it open/draft.

Blockers:

1. Resolve verified rendering, caption, PDF and retry/recovery defects in a separately scoped audit-fix session/PR after establishing the correct current base.
2. Resolve/triage the high-severity dependency advisory and pin a reproducible tested Python dependency set.
3. Establish an independent original-scope and educational correctness acceptance process; current model-assisted checks cannot certify the requested full scope by themselves.
4. Supply an explicitly authorized staging environment, secure configuration, test student identity, provider connectivity and budget ceiling.
5. Apply/test migrations only there; test RLS/Storage ownership and real worker/broker recovery.
6. Produce and inspect the real DBMS lesson's script, evidence, voice, video, captions, PDF and exactly three questions, covering all eleven requirements without any duration target.
7. Run representative long 1080p and failure-injection acceptance before claiming scalability.

## 14. Recommended next steps and retained evidence

1. **First fix small deterministic release failures:** R01, R09, R10 and R11, with regressions that currently fail. Add R08 missing-object recovery. Do not weaken citation/coverage assertions.
2. Resolve dependency advisory and re-run local/CI checks on a known committed head. Correct checkout provenance with an approved branch/session workflow; do not reset/overwrite the preserved working snapshot.
3. Review DBMS scope independently and define expected teaching artifacts/examples for all eleven subtopics before provider spend.
4. Confirm a staging project and minimal provider spend ceiling through secure configuration, then run one complete job. Inspect actual artifacts and compare the scope/report to real content, not API success flags.
5. Add real DB/Redis/Storage kill/restart/cancel tests and representative resource measurements; only then consider release promotion.

New audit-only deliverables:

- This report, `docs/release-readiness-audit.md`.
- `docs/audit/reproduce_release_findings.py` and `release-evidence.json`.
- `docs/audit/renderer_entrypoint_audit.mjs` and `renderer-evidence.json`.
- `docs/audit/control_render.mjs` (explicitly not the product entrypoint).
- `docs/audit/browser_audit.mjs` and `browser-evidence.json`.
- `docs/audit/media_pdf_audit.py`, `media-evidence.json`, `pdf-evidence.json`.
- `docs/audit/dependency-evidence.json`, `provenance-evidence.json` and a small PDF-loss diagnostic image.

Large synthetic media, packages, fonts and raw PR diffs live only under ignored scratch/cache locations (or renderer's ignored public test fixtures). They are not real educational deliverables. Artifact hashes, tool versions and boundaries are retained in evidence JSON. The scratch artifacts may not survive a new sandbox.

### Reproduction prerequisites

Use a disposable audit environment, not production. Backend requirements suffice for the core challenge harness. Extra local audit tooling is separate from application dependencies:

```bash
.venv/bin/pip install pymupdf pglast
npm install --prefix .cache/audit-tools --no-audit --no-fund \
  @ffmpeg-installer/linux-x64 @ffprobe-installer/linux-x64 \
  @sparticuz/chromium playwright-core
```

The recorded Chromium 158 audit binary and its packaged libraries were extracted with the package's `executablePath`/`inflate` APIs to `/tmp/chromium` and `/tmp/al2023/lib`; this is an audit host setup, not a deployment recommendation. Set PATH to the static test FFmpeg/ffprobe executables, provide Noto font paths, and prepare the local fontconfig file/control props before the media/browser harnesses. Versions/hashes are in provenance evidence. `renderer_entrypoint_audit.mjs` prepares its two-second tone and props; `control_render.mjs` uses those props with explicit browser selection. Browser fixtures require the unmodified dev server with public **audit placeholders** and intercept all external/auth/job responses; never reuse its synthetic session as a security test of real Auth. No provider keys are necessary for these harnesses.

The definitive success condition remains **NOT TESTED/BLOCKED**: a real authenticated student's topic must produce a correctly researched, fully taught, evidence-verified Hindi/Hinglish lesson with usable subtitles, complete PDF notes, exactly three questions, verified original scope and secure delivery. Current passing mocks and synthetic controls do not meet that condition.
