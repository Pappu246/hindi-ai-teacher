# Audit re-validation — R01–R12 against current source

> Independent re-validation of the prior release-readiness audit findings
> (`docs/release-readiness-audit.md`) against the **current committed source** on
> session branch `arena/b5a2fe22-hindi-ai-teacher`, tip `e657d82`. Each finding is
> confirmed or rejected with concrete source evidence. Date: 2026-12-03.
>
> Scope: the 12 core release-readiness findings (R01–R12). Confirmed here means the
> referenced fix is present and wired into the code path. It does **not** mean a live
> provider/infrastructure acceptance was run — those remain in the unverified
> category. LLM-bound semantic checks are marked partial where negative gates were
> added but the semantic property is not deterministically proven.

## Re-validation matrix

| ID | Original finding | Status | Source evidence (current tip `e657d82`) |
|---|---|---|---|
| **R01** | `CHROME_BIN` omitted from `selectComposition` | **Confirmed fixed** | `backend/video_renderer/render.mjs`: `selectComposition` (line 17) and `renderMedia` (line 25) both spread `browserExecutable: process.env.CHROME_BIN` (lines 22, 36) when `CHROME_BIN` is set. Same verified browser config reaches both calls. |
| **R02** | Objective teaching depth accepted from unrelated supported span | **Partial** (LLM-bound) | `coverage.py` prompt requires "Evaluate semantic teaching depth for EVERY objective, not keyword presence" (line 85); `validate_assessments` requires the teaching excerpt to be a substring of verified narration with supported, cited claims (lines 103–119). Semantic depth itself is an LLM judgment, not deterministically proven. |
| **R03** | Omitted original requirements invisible to completeness | **Partial** (LLM-bound) | `scope_review.validate_audit` re-checks plan fingerprint, hallucinated subtopic/objective refs, objective-ownership (one objective cannot self-certify multiple distinct requirements), unrepresented subtopics/objectives, uncovered items, hard-block kinds; `complete` and blocking findings are mutually exclusive. The residual "model claims complete" is an inherent LLM boundary. |
| **R04** | Repeated shallow explanation counts for distinct objectives | **Confirmed fixed** | `coverage.py::coverage_report` (lines 118–142): `owners` maps normalized narration → subtopic; a reused entire explanation adds both to `repeated`, and `complete = section["coverage"]["complete"] and subtopic["id"] not in repeated`. Reused subtopics are reported in `repeated_subtopics`. |
| **R05** | Incorrect definition accepted if model mislabels evidence | **Partial** (numeric gate added) | `numeric_entailment.numeric_claim_disagreement` (wired in `fact_checking._apply_verdicts`, line 218) downgrades a Supported quantity claim whose value is absent from every excerpt. Broad semantic entailment remains LLM-bound. |
| **R06** | Obvious formula error accepted with contradictory evidence | **Confirmed fixed** | `arithmetic.numeric_equality_issue` rejects false numeric equalities (`2 + 2 = 5`); new `arithmetic.symbolic_formula_issue` (wired at `fact_checking.py:208` and delivery gate `pipeline.py:43`) fails closed on `<formula>`-tagged non-numeric equalities. |
| **R07** | Greeting/heading spans permanently fail full-text claim gate | **Confirmed fixed** | `pipeline.require_verified_narration` (lines 49–54): a closed set of standalone opening salutations (`नमस्ते`/`नमस्कार`/`Hello`) is exempted from claim coverage; the following sentence is still verified. |
| **R08** | Missing render object remains a successful checkpoint; resume does zero re-renders | **Confirmed fixed** | `video.py`: `_missing_object` (line 41), `_restore_cached_render` (line 196) unlinks invalid/missing destinations and validates AV streams via `_validate_av_streams` (line 214); `validate_delivery` (line 225) re-validates final artifact. Missing/corrupt objects trigger regeneration. |
| **R09** | Browser cross-origin VTT fails despite CORS | **Confirmed fixed** | `frontend/app/page.tsx:100`: `<video crossOrigin="anonymous" ...>` with the `<track>` subtitle element. Sets cross-origin behavior before the track source. Real bucket CORS remains a staging prerequisite. |
| **R10** | Hindi PDF content disappears after Latin paragraph | **Confirmed fixed** | `notes.py::write_pdf` (line 26) isolates each paragraph in FPDF's `local_context()` (line 53), preventing fallback-font state leakage. Multi-page text-fidelity regression compares all ordered printable text. |
| **R11** | Real `httpx.ReadTimeout → httpcore` cause chain calls mark_failed, not retry | **Confirmed fixed** | `tasks/pipeline.py::is_transient_error` (lines 93–108): walks the explicit `__cause__` chain with a `seen` cycle guard, retains HTTPX's mapped `TransportError`, treats concrete HTTP responses as authoritative (408/429/5xx retry; 4xx do not). |
| **R12** | npm reports high-severity renderer dependency advisories | **Confirmed fixed** | `video_renderer/package.json`: Remotion `4.0.548` (patched, addresses CWE-770/Zod `<4.6.6` advisory), `ws` overridden to `8.23.1`. `npm audit` on renderer and frontend: 0 vulnerabilities. |

## Dependency security re-verification

- **Backend (`pip-audit`, canonical install path):** 0 vulnerabilities. A local-only
  run flagged `setuptools 66.1.1` (7 advisories) — confirmed a **local test-venv
  artifact** (that venv lacked `build-requirements.txt`, which pins
  `setuptools>=84.1,<85`). Re-running with build-requirements upgrades setuptools to
  84.2.1 and reports 0. The Docker images install build-requirements first, so the
  deployed environment is clean. No code change needed.
- **Renderer + frontend (`npm audit`):** 0 vulnerabilities each.

## Regression evidence (re-run on `e657d82`)

- Backend: **336 passed, 2 skipped** (skips = Noto-font PDF tests, pre-existing).
- Frontend: lint clean, build + TypeScript OK.
- Renderer: contract 5/5.
- `compileall` OK; `git diff --check` clean.

## Summary

- **Confirmed fixed (deterministic, source-verified):** R01, R04, R06, R07, R08, R09,
  R10, R11, R12.
- **Partial (negative gates added, semantic property LLM-bound):** R02, R03, R05.
- **Not applicable / unverified (live infra required, not run):** real provider
  lessons, Sarvam pronunciation, subtitle/audio sync, Postgres concurrency under
  load, Storage deletion/CORS, worker crash-recovery, Docker non-root runtime,
  staging/production acceptance.

No finding was downgraded or removed to make CI pass; no existing test was weakened.

## End-to-end student workflow trace (`Pipeline.run`, current tip)

The full student workflow is wired with a gate at every stage. Verified by tracing
`backend/app/services/pipeline.py::run`:

1. **Input validation** — `resolve_scope_context` validates persisted job context
   before it reaches any model; invalid context → `NeedsReview` (scope gate blocked).
2. **Planning** — `coverage.plan` (cached). Then R03 scope gate: `validate_plan` +
   `scope_review.review` + `validate_audit` (fingerprint, references, blocking
   findings re-checked even for cached audits). Failure → `NeedsReview`.
3. **Per-subtopic loop:**
   - **Research** — `research.search` with the subtopic's own queries (one provider
     call per subtopic, F-07). No trusted evidence → `NeedsReview`.
   - **Drafting (2 targeted attempts)** — `content.generate_script` with
     `language_mode` threaded in (F-04), scope context, cache key.
   - **Verifying** — `facts.verify_script` → `_apply_verdicts` with R05 numeric,
     R06 symbolic, arithmetic gates.
   - **Delivery gate** — `require_verified_narration(script, ...)` (R07 greeting
     exemption + arithmetic/symbolic re-check).
   - **Surfaces verification** — visible on-screen text, visual descriptions and quiz
     answers verified through a separate `verify_script` + `require_verified_narration`.
   - **Coverage** — `coverage.assess` + `validate_assessments` (R02/R04 alignment);
     incomplete → `NeedsReview` with feedback, retry once.
   - **Publishable** — citations merged from script + surface verification.
4. **Pre-media gate** — `coverage_report` complete check **before TTS**: incomplete or
   repeated teaching blocks delivery before any paid media is generated.
5. **Combine** — global scene numbering, citations merged, **exactly 3 revision
   questions** selected across the whole lesson.
6. **TTS** — `tts.synthesize_script` with checkpoint.
7. **Rendering** — `video.assemble_and_store` with `validate_delivery` validator (R08
   checkpoint recovery: missing/corrupt objects regenerate, AV streams validated).
8. **Final coverage** — `coverage_report` with rendered scene IDs + measured duration;
   incomplete → `NeedsReview`.
9. **Notes** — `notes.generate` (PDF, R10 font-context isolation).
10. **Result** — `status: completed` with script, plan, coverage, revision_questions.

**Boundary:** this trace confirms the gates are wired and fire in the correct order
through the real code path. It is a local, provider-free trace. Live provider lessons,
Sarvam TTS, real rendering and Storage delivery remain unverified (infra-blocked).
