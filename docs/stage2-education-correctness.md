# Stage 2 — Education & AI correctness

> Work on session branch `arena/b5a2fe22-hindi-ai-teacher`. Stage 1 (quotas, deletion,
> research, formula, API hardening, non-root containers, ws override) is already
> committed and pushed. This document records the Stage 2 education/AI-correctness
> hardening: what was made deterministic, the regression evidence, and what remains
> LLM-bound by nature. Date: 2026-12-03.

**Scope.** Strengthen the education- and AI-correctness gates with deterministic,
independently re-checkable negative findings, without rebuilding the pipeline and
without weakening existing tests. No provider-backed lesson, staging acceptance, or
production-readiness claim is made here.

## What changed

### F-04 — `language_mode` applied end-to-end

Previously `language_mode` was stored on the job but never actually changed the
generated content. Now it is applied:

- `backend/app/services/content.py`: new `apply_language_mode(policy, mode)` with a
  bounded override table (`hi-en` keeps the education-level default; `hi` forces
  Hindi explanation + Hindi notes with essential English keywords; `hinglish` forces
  Hinglish explanation + Hinglish notes with English technical keywords). Unknown
  mode raises `ValueError("Unsupported language mode: ...")`; an empty override
  deep-copies the policy unchanged.
- `generate_script(..., *, scope=None, language_mode="hi-en")` computes the policy
  through `apply_language_mode(get_language_policy(education_level), language_mode)`,
  stores `language_mode` in `user_payload` and `output_contract`.
- `GeneratedScript` validates that the stored `language_policy` equals
  `apply_language_mode(get_language_policy(education_level), language_mode)`; a
  mismatch is rejected ("Language policy does not match education level and
  language mode").
- `backend/app/services/pipeline.py`: `run()` reads `language_mode = str(job.get("language_mode") or "hi-en")`, passes it to `generate_script`, and includes it in the cache key.

**Boundary.** Default `hi-en` reproduces prior behaviour exactly, so existing content
is unchanged. Mode selection is a content-policy switch; it is not a correctness
proof.

### R05/R06 — numeric claim-vs-evidence consistency guard

New `backend/app/services/numeric_entailment.py`. For a claim marked `Supported` that
states a specific quantity (a numeric value with a unit), `numeric_claim_disagreement`
checks that the value appears in at least one valid supporting excerpt. Absence is a
negative finding: the excerpt does not actually back that number even if the model
labeled the claim Supported.

- Only quantity values carrying a unit are checked; unit-less numbers (usually
  equations/derivations) are left to the arithmetic guard.
- Compound equalities are left to `numeric_equality_issue`.
- Devanagari digits are normalized to ASCII before comparison.
- Bounded: `_MAX_TEXT_CHARS = 4000`, `_MAX_NUMBERS = 32`; overrun returns a
  "requires independent review" finding (fail-closed), never a silent pass.
- Hindi particles (`का/की/को/में/...`) are excluded from unit labeling so prose like
  "25 का" is not misread as a quantity with unit "का".
- No `eval`/`exec`, no model calls. `None` means "no negative finding under this
  grammar", **not** proof that the excerpt entails the whole claim.

Wired into `_apply_verdicts` (`fact_checking.py`) after the arithmetic guard and before
the dispute/conflict guards; a firing sets status to `Needs More Evidence`, clears
citations, and removes the scene.

### R06 — symbolic / unit-formula fail-closed guard

New `symbolic_formula_issue` in `backend/app/services/arithmetic.py`. A `<formula>`-tagged
claim whose inner text is not a pure numeric equality (symbolic letters, units,
superscripts, non-equality derivations) lies outside the independently checked
arithmetic grammar and must not be published as auto-verified.

- Only `<formula>`-wrapped content is considered. Pure numeric tagged formulas still
  pass through `numeric_equality_issue` unchanged.
- Prose mentions of units/numbers are handled by the quantity guard, not this one, so
  they are not double-flagged.
- Free-form derivations in prose remain LLM-bounded (not deterministically detectable).
- Wired into `_apply_verdicts` after the arithmetic guard; `None` means "not flagged",
  not "proven correct".
- Also re-checked at the delivery gate `require_verified_narration` (`pipeline.py`),
  alongside the existing arithmetic re-check, so a cached Supported verdict cannot
  bypass the new symbolic guard. Pure numeric tagged formulas still pass.

## Fix matrix

| ID | Implementation and verification | Closure boundary |
|---|---|---|
| F-04 | `language_mode` applied end-to-end: `apply_language_mode` override table, `generate_script` computes policy through it, `GeneratedScript` validates policy == level+mode, pipeline threads `job["language_mode"]` incl. cache key. 6 content regression tests; default `hi-en` preserves prior behaviour. | Mode is a content-policy switch; not a correctness proof. |
| R05 (numeric) | `numeric_claim_disagreement`: a Supported quantity claim whose value is absent from every valid excerpt is downgraded to `Needs More Evidence`. Bounded, no eval/model calls. 10 unit + integration tests. | Value-presence, not general entailment. Paraphrase/derived values remain LLM-bounded. |
| R06 (symbolic) | `symbolic_formula_issue`: `<formula>`-tagged non-numeric equalities fail closed to independent mathematical review. 11 unit + integration + delivery-gate tests. | Only tagged formulas; prose derivations remain LLM-bounded. |

## Regression evidence

- Backend suite on session branch tip `5e79196`: **336 passed, 2 skipped**
  (baseline at Stage 1 tip `7fa3a84`: 310 passed, 2 skipped). The 2 skips are
  font-dependent PDF tests (Noto fonts unavailable in the sandbox) and predate Stage 2.
- `compileall` over `app` and `tests`: OK.
- `git diff --check`: clean.
- New test files: `backend/tests/test_numeric_entailment.py`, `backend/tests/test_symbolic_formula.py`; extended `backend/tests/test_content.py` (F-04) and `backend/tests/test_dynamic_pipeline.py` (fake signature).

## Remaining LLM-bound items (deliberately not faked as deterministic)

- **R02 teaching depth.** Semantic teaching depth is evaluated by the LLM in
  `coverage.py` ("Evaluate semantic teaching depth for EVERY objective, not keyword
  presence"). `scope_review.validate_plan` enforces the structural minimum (every
  subtopic has a teachable-core objective). Semantic depth itself is not
  deterministically decidable and is not claimed to be solved.
- **R05 broad entailment.** General semantic entailment is an LLM judgment. The
  deterministic gates (arithmetic, quantity-presence, disputed/conflicting excerpts,
  symbolic-formula) provide negative findings, but do not prove entailment of a whole
  claim from an excerpt.
- **R03 scope self-certification.** `validate_audit` already re-checks plan fingerprint,
  hallucinated subtopic/objective references, objective-ownership (one objective may
  not self-certify multiple distinct requirements), unrepresented subtopics/objectives,
  uncovered items, and hard-block kinds; `complete` and blocking findings are mutually
  exclusive. The residual "model claims complete" is an inherent LLM boundary.

## Provenance and workflow

- All work on session branch `arena/b5a2fe22-hindi-ai-teacher`; three Stage 2 commits
  (`75881cc`, `563fe27`, `5e79196`) pushed to the remote branch. Nothing merged to
  `main`, no force push, no PR update, no deploy, no migration.
- Independent verification: `git ls-remote` confirms remote tip `5e79196`; local tree
  clean; tests re-run on the committed tip.
