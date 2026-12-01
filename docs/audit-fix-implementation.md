# Audit-fix implementation — PARTIAL / DO NOT MERGE

> Historical checkpoint from the preceding implementation turn. Superseded by [the final session review](session-review/final-review.md). The user subsequently authorized pushing this same branch and updating PR #10. The no-push/separate-PR discussion and four-failure count below describe that earlier checkpoint, not the final session result. Current adversarial results retain R02/R03/R05 failures; the bounded R06 numeric reproduction now rejects. Historical logs remain preserved.

Date: 2026-12-01. Repository: `Pappu246/hindi-ai-teacher`.

**Release decision remains FAIL. This does not fulfill the complete R01–R12 acceptance request.** Reproduced infrastructure/delivery defects have fixes and regression evidence; four adversarial educational-content checks still fail. No provider-backed lesson, staging acceptance, production-readiness claim, or new pull request is being reported.

## Provenance and workflow

- Fetched PR #10's implementation branch and queried its metadata before edits. Exact head: `3d1cb92d7eec5156a28faf53d56637aca841e0da`.
- Compared all 96 tracked implementation files against that tree: zero content differences before adopting its index and fast-forwarding the existing local branch to the verified head. Preserved the independent audit and its untracked evidence. No reset, force push, branch deletion, or merge commit.
- Work remains on `arena/c4d7f561-hindi-ai-teacher`. This Arena session cannot create/switch to `feature/audit-fixes`; its branch is also PR #10's head. Creating a separate PR **against that same head** requires a new Arena session on the requested fix branch. Pushing here would instead alter PR #10, so no push or PR creation was performed.
- Last `gh pr view 10 --json state,isDraft,headRefName,headRefOid,baseRefName`: OPEN, draft, unchanged remote head above, base `feature/e2e-testing`. Nothing merged or closed.

The original independent audit remains `docs/release-readiness-audit.md`. New evidence is under `docs/audit-fixes/`; baseline evidence under `docs/audit/` is not a statement about the repaired checkout. Exception: `docs/audit/renderer-evidence.json` was regenerated as an explicitly identified original-script control with patched dependencies; its provenance field documents this. Its original FAIL conclusion is unchanged.

## Fix matrix

| ID | Implementation and verification | Closure boundary |
|---|---|---|
| R01 | `backend/video_renderer/render.mjs` passes `CHROME_BIN` as `browserExecutable` to **both** `selectComposition` and `renderMedia`. Node boundary regressions exercise configured/default modes through the actual entrypoint. Real configured-browser entrypoint now renders without a browser download. | Reproduced blocker fixed locally. Synthetic two-second artifact, not a lesson. |
| R02 | **Unfixed.** A supported candidate-key sentence can still be accepted as teaching a lossless-join worked example when given an incorrect assessment verdict. | Semantic teaching-depth gate still fails. |
| R03 | **Unfixed.** A plan omitting ten independently expected undergraduate DBMS subtopics can still call its own one-subtopic scope complete. | No independently grounded original-requirements contract has been implemented. |
| R04 | `coverage_report` independently detects identical whole explanations reused across distinct subtopics and marks all involved subtopics partial. Pipeline checks this report **before TTS**, as well as at final delivery. Added unit and orchestration regressions; audit's identical-explanation case now rejects. | Exact-duplication case fixed. Whitespace normalization only; paraphrased repetition and objective-level semantic reuse are **not** established as solved. This negative check is not proof of relevance/depth. |
| R05 | **Unfixed.** An actual but contradictory retrieved excerpt can still accompany a false definition labeled Supported by the model. | Excerpt presence is not independent entailment. |
| R06 | **Unfixed.** The controlled `2 + 2 = 5` claim with actual `2 + 2 = 4` evidence still passes if the model labels it Supported. | No independent mathematical/semantic correctness gate has been implemented. |
| R07 | `require_verified_narration` exempts only standalone opening `नमस्ते!`, `नमस्कार।`, `Hello!`-style salutations from claim coverage, using an explicit closed set with a sentence delimiter. Three factual-prefix attacks remain blocked. | Reproduced greeting case fixed; this is not a general nonfactual-span classifier. Unknown connective prose still conservatively requires verification. |
| R08 | Cache reads accept an optional artifact validator. Invalid render checkpoints are replaced atomically **only after successful regeneration**; other stages remain reusable. Production Postgres store adds an explicit upsert replacement under the existing job session lock. Chunk restore checks job-scoped paths, positive finite duration, A/V streams, duration agreement and full FFmpeg decoding. Missing/corrupt chunks regenerate individually. The outer video checkpoint also validates final MP4 and basic subtitle structure so it cannot skip repair. | Actual Remotion/FFmpeg recovery passes with local in-memory object transport. Live Supabase/Redis, DB replacement execution and kill/restart testing remain untested. |
| R09 | `frontend/app/page.tsx` sets `crossOrigin="anonymous"` on the video before loading its cross-origin subtitle track. Actual Chromium now reports VTT `readyState=2`, versus baseline 3. | Actual browser/intercepted delivery endpoints; real private Storage CORS/signed URLs remain staging prerequisites. Both MP4 and VTT hosts must provide suitable CORS headers. |
| R10 | `write_pdf` isolates each paragraph in FPDF's public `local_context()`, preventing fallback-font state from leaking out of Latin headings. Multi-page regression compares **all ordered printable text**, not keywords; checks both embedded font descriptors. Short PDF raster visually inspected. | Reproduced Hindi loss/word-spacing failure fixed with fpdf2 2.9.0 / uharfbuzz 0.57.0. Raw extraction still includes an extra U+0003 shaping-cluster control character; only controls/whitespace are normalized in the comparison, never printable text. |
| R11 | Retry classification walks the explicit cause chain with cycle protection, retaining HTTPX's mapped transient type rather than inspecting only HTTPCore's deepest cause. Concrete HTTP status errors remain authoritative: 408/429/5xx retry; 400/401/403/404 do not. Implicit context is not followed. | Actual loopback HTTPX→HTTPCore timeout now chooses Celery retry. Broker-backed execution not tested. |
| R12 | Targeted compatible update: all three direct Remotion packages `4.0.534 → 4.0.548`; transitive Zod now `4.6.7`. Clean install, composition contracts, browser propagation contracts, actual rendering and recovery pass. | Renderer audit now 0 vulnerabilities. This is an npm advisory result, not proof of absence of all security defects. |

### R08 repair safeguards and limitations

Missing means HTTP 404, or HTTP 400 with the explicit structured Storage payload `statusCode: 404`, `error: not_found`. Generic 400s, 401/403, 429 and 5xx propagate; network errors and command timeouts are not converted into an expensive regeneration loop. Invalid metadata and invalid media fail validation. Cancellation is checked again before regeneration and before writing replacement checkpoints; failed regeneration retains the previous checkpoint. No schema migration is needed: replacement uses the existing `(generation_job_id, checkpoint_key)` primary key.

The real-media recovery harness observed renderer calls **[1, 2, 1, 1]**: initial two scenes, only scene 1 when missing, only scene 1 when corrupt. Missing final MP4 and invalid VTT reassembled without re-rendering valid chunks. A 403 propagated without rendering. Final artifact duration: **4.053 seconds**, full decode passed. Store and transport are deliberately in-memory; these are not staging or worker-death results.

Cached objects are downloaded and decoded during validation, adding I/O/CPU proportional to media length; no new lesson-duration or scene cap was introduced. Subtitle validation is structural, not speech alignment or exhaustive subtitle-content validation. Existing completed jobs and already cached PDFs are not retroactively rewritten by this change; repairing previously delivered PDFs requires explicit artifact regeneration in an authorized environment.

## Dependency investigation — all eight high entries

Baseline entries were all connected to **one** advisory, `GHSA-mrhx-c7xc-m3w5` / CWE-770: Zod `<4.6.6` can exhaust memory validating oversized constrained collections. These are eight affected package entries, not eight separately reproduced exploits.

| Baseline affected package | Path/role | Remediation |
|---|---|---|
| `zod` | Vulnerable transitive parser, advisory root | Resolved to 4.6.7 |
| `@remotion/elevenlabs` | Studio transitive consumer of Zod | 4.0.548 aligned dependency tree |
| `@remotion/media` | Studio transitive consumer of Zod | 4.0.548 aligned dependency tree |
| `@remotion/openai-whisper` | Studio transitive consumer of Zod | 4.0.548 aligned dependency tree |
| `@remotion/studio-protocol` | Studio transitive consumer of Zod | 4.0.548 aligned dependency tree |
| `@remotion/studio` | Brings the consumers above | 4.0.548 aligned dependency tree |
| `@remotion/codemods` | Via studio-protocol | 4.0.548 aligned dependency tree |
| `@remotion/bundler` | Direct dependency, brings Studio | 4.0.548 direct pin |

No blind `npm audit fix`, major upgrade, forced override, or React/Next upgrade. Renderer and core Remotion versions were aligned to avoid internal incompatibility. Production exploit reachability through this application's render-props path was **not established**; the worker imports the bundler, but this is not equivalent to exposing every Studio integration API. Patching removes the known vulnerable version regardless. `dependency-tree.txt` and the before/after audit JSON retain the dependency evidence. Added PyMuPDF solely for PDF regression extraction; application PDF generation remains FPDF.

## Executed verification

Logs: `docs/audit-fixes/check-results.txt`, `regressions-before.txt`. All commands run locally, not on a deployed staging service. Local font environment used:

```sh
export PDF_DEVANAGARI_FONT="$PWD/.cache/fonts/NotoSansDevanagari-Regular.ttf"
export PDF_LATIN_FONT="$PWD/.cache/fonts/NotoSans-Regular.ttf"
```

| Command/check | Actual result |
|---|---|
| `.venv/bin/pytest -q backend/tests` with Noto font environment above | **151 passed, 1 warning**, no skips. Warning is existing Starlette/httpx deprecation. |
| Focused new/extended tests against archived exact HEAD implementation | **28 failed, 12 passed** (exit 1). Several failures are deliberately new API contracts absent in the baseline, not 28 separate defects. Behavioral failures include PDF loss, greeting overblocking, missing/corrupt chunk recovery and repetition. |
| `.venv/bin/pytest -q backend/tests/test_audit_fixes.py backend/tests/test_recovery_and_delivery.py` | **40 passed, 1 warning**. Existing assertions retained; extended mock now handles validation/full-decode boundaries. |
| `cd frontend && npm ci && npm run lint && npx tsc --noEmit && npm run build && npm audit --json` | **PASS**, 0 audit vulnerabilities. npm warns that the existing ESLint version is unsupported; no unrelated upgrade made. |
| `cd backend/video_renderer && npm ci && npm run test:contract && npm audit --json` | **PASS**: 3 existing duration/composition contracts + 2 new configured/default browser contracts; 0 audit vulnerabilities. |
| `TEST_RENDER_ENTRY=.cache/render-before.mjs node test-browser-config.mjs` in renderer, with original `git show HEAD:backend/video_renderer/render.mjs` saved to that control path | **FAIL before**; current entrypoint **PASS after**. Both calls must receive the configured executable; boundary doubles do not render media. |
| Original renderer script using real local Chromium, then current `render.mjs` using the same browser and patched dependencies | Original **FAIL** downloading Chrome despite usable `CHROME_BIN`; fixed **PASS**, no download. Control re-run uses 4.0.548 dependencies, explicitly recorded. |
| Actual fixed product entrypoint, synthetic tone/slide | **PASS**, 1920×1080 video + audio, **2.005 seconds**; full FFmpeg decode passed. Inspected frame shows Hindi subtitle. One pre-existing diagram-arrow glyph appears missing in this local font environment; this is not a lesson-visual-quality acceptance claim. |
| `AUDIT_OUTPUT=docs/audit-fixes/browser-evidence.json node docs/audit/browser_audit.mjs` with local Next fixture UI | **7 checks PASS**, no page errors, MP4 plays, `crossOrigin=anonymous`, cross-origin VTT **readyState 2**. Auth/API/storage responses synthetic/intercepted. Server stopped after verification. |
| Multi-page PDF extraction/embedding regression and inspected short PDF raster | **PASS**, initial Hindi words retained after Latin heading. `pdf-evidence.json`, `pdf-after.png`. No generated lesson notes tested. |
| Real loopback HTTPX timeout challenge through actual task method | **PASS**, chain `httpx.ReadTimeout → httpcore.ReadTimeout`, event `retried`. Execute/DB hooks mocked. |
| `.venv/bin/python docs/audit-fixes/check_render_recovery.py` with actual browser and FFmpeg | **PASS**, production renderer/assembler/cache; local synthetic objects, no external service. |
| `.venv/bin/python docs/audit-fixes/check_content_gates.py` | **FAIL, exit 1**, exactly **R02/R03/R05/R06** still fail. R04/R07 and seven existing safeguards pass. This failure is retained, not reclassified as a unit-suite success. |
| `.venv/bin/python -m compileall -q backend/app backend/tests` and `git diff --check` | **PASS** |
| Fresh remote CI for these edits | **NOT RUN**. Work is not pushed because that would modify PR #10 instead of the requested separate PR. Local workflow-equivalent commands above passed; these are not a new GitHub Actions result. The earlier rerun request for baseline run 46664831370 was rejected by GitHub. |

Before-suite reproduction used an ignored, isolated source copy, without changing branches or replacing the working implementation:

```sh
mkdir -p .cache/fixes/baseline
# Archive immutable verified PR10 baseline, then overlay only the regression tests.
git archive HEAD backend | tar -x -C .cache/fixes/baseline
cp backend/tests/test_audit_fixes.py .cache/fixes/baseline/backend/tests/
cp backend/tests/test_recovery_and_delivery.py .cache/fixes/baseline/backend/tests/
.venv/bin/pytest -q .cache/fixes/baseline/backend/tests/test_audit_fixes.py \
  .cache/fixes/baseline/backend/tests/test_recovery_and_delivery.py
```

For media reproductions in this sandbox:

```sh
export PATH="$PWD/.cache/audit-bin:$PATH"
export CHROME_BIN=/tmp/chromium
export LD_LIBRARY_PATH=/tmp/al2023/lib
export FONTCONFIG_FILE="$PWD/.cache/audit/fonts.conf"
AUDIT_OUTPUT=docs/audit-fixes/renderer-evidence.json node docs/audit/renderer_entrypoint_audit.mjs
.venv/bin/python docs/audit-fixes/check_render_recovery.py
ffmpeg -v error -xerror -i .cache/fixes/resume-final.mp4 -f null -
```

The ignored audit-tool prerequisites and font provisioning are described in the independent audit. These temporary binaries are not committed or a deployment dependency. Output hashes are in `artifact-hashes.json`; large media and transient experiment files remain ignored. The pre-existing 60-minute black/sine stress fixture was not reinterpreted as real educational generation or newly re-run here.

## Remaining engineering work — acceptance is not satisfied

1. **R03:** independently source and validate a topic/level requirements inventory before comparing a plan against it. The planner cannot certify its own universe of requirements; hardcoding only the audit's DBMS list would not solve arbitrary user topics.
2. **R02 and generalized R04:** link each required objective to independently checked teaching evidence, with verifiable worked steps/results and cross-objective redundancy checks. Another model saying “covered,” length thresholds, or keyword matching would not establish this.
3. **R05/R06:** independently validate evidence entailment/contradiction and mathematical/code results. Existing invalid-ID, fabricated-excerpt and unsupported-verdict rejection safeguards remain working but are insufficient when the verdict itself is false. These defects were **not** disguised with audit-specific string filters or by disabling tests.
4. Validate repairs under actual authorized staging Auth/Storage/RLS, Postgres checkpoint replacement, Redis/Celery ownership, cancellation and worker crash/resume. Confirm real Storage CORS on both MP4 and VTT. Test long content-driven lessons without arbitrary substitute caps.
5. Reverify a genuine complete researched Hindi educational lesson: actual sources, factual/semantic review, Sarvam audio, full video/timing, mixed-script PDF, exactly three accurate revision questions and independent original-scope coverage.

### Live staging remains BLOCKED

No live provider generation, production settings/credentials changes, SQL/migrations, or cloud mutation was performed. Required before any paid/live run:

- Explicit staging project/deployment designation and authorized isolated test users;
- Secure server-side staging Postgres/Storage, Redis/Celery and provider configuration; service-role secrets must never enter browser configuration or chat;
- Confirmed egress to required providers, configured fonts/Chromium/media tools and Storage CORS;
- Approved provider-spend ceiling and the lesson/test matrix;
- Agreement on independent scope/factual/educational acceptance evidence, then real recovery and artifact inspection.

Connected-app availability alone does not meet these requirements. There is no fabricated staging lesson or real E2E pass.

## Separate PR handoff (not created)

Requested title: **`fix: resolve release audit blockers`**. Intended base: PR #10's implementation branch, `arena/c4d7f561-hindi-ai-teacher`. Intended head: `feature/audit-fixes`, in a new Arena session based on verified `3d1cb92`.

When workflow permits, carry this saved patch and evidence into that session; retain the unresolved matrix and open only a clearly **draft/partial** PR until R02/R03/R05/R06, generalized educational validation and staging acceptance are actually satisfied. The description should link this report and the independent audit, list the defect/file/regression matrix above, show the targeted Remotion/Zod remediation, preserve exact test results and explicitly state the unresolved failures, live-generation BLOCKED status, and staging prerequisites. **Keep PR #10 open and merge nothing.**
