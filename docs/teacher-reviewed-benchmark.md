# Teacher-reviewed benchmark

> Provider-free benchmark of lesson scenarios reviewed by a teacher, validated
> against the deterministic correctness gates. Live on session branch
> `arena/b5a2fe22-hindi-ai-teacher`. Date: 2026-12-03.

## What it is

A benchmark of teacher-reviewed lesson scenarios. For each scenario a teacher
annotated the **expected outcome** of each deterministic gate. The test suite
(`backend/tests/test_teacher_benchmark.py`, scenarios in
`backend/tests/teacher_benchmark.py`) asserts the gates reproduce those
teacher-approved outcomes.

It is **provider-free**: it exercises the deterministic positive/negative gates
against teacher-approved fixtures — fact-check guards, delivery gate, coverage,
scope validation, math guards, and question selection — **not** a live model.
No `OPENAI_API_KEY` or other provider access is required to run it.

## Scenarios

| # | Subject / topic | What the teacher reviewed | Gates exercised |
|---|---|---|---|
| 1 | Science — चंद्रग्रहण (class 9_10) | Correct numeric astronomy fact passes when evidence matches; contradictory value is rejected | `numeric_claim_disagreement`, `_apply_verdicts` |
| 2 | Math — त्रिभुज का क्षेत्रफल (class 9_10) | Correct numeric formula passes; wrong numeric formula rejected; symbolic formula fails closed | `numeric_equality_issue`, `symbolic_formula_issue`, `_apply_verdicts` |
| 3 | History — मंगोल साम्राज्य (class 6_8) | Every subtopic must carry a teachable-core objective (structural scope minimum) | `ScopeReviewService.validate_plan` |
| 4 | Cross-subject delivery + coverage | Verified narration passes the delivery gate; unverified narration is blocked; reused explanation is partial | `require_verified_narration`, `coverage_report` |
| 5 | Revision questions | The final lesson carries exactly 3 revision questions spread across subtopics | `select_revision_questions` |
| 6 | Language mode (F-04) | Each mode (hi / hinglish / hi-en) yields its intended policy; unknown mode rejected | `apply_language_mode`, `get_language_policy` |
| 7 | Citation provenance | A claim citing a source ID absent from the evidence is rejected; only grounded citations publish | `_apply_verdicts` |

## Honest boundary

Only expectations the **deterministic gates** can enforce are in this benchmark.
Semantic properties that remain LLM-bound are **not** claimed as deterministically
tested:

- **R02 teaching depth** — semantic depth is an LLM judgment.
- **R03 scope completeness claim** — the "model claims complete" boundary is
  LLM-bound; only the structural minimum (teachable-core objectives) is tested here.
- **R05 broad entailment** — general entailment is an LLM judgment; only
  numeric value-presence is tested.

A teacher can extend the benchmark by adding a scenario to
`backend/tests/teacher_benchmark.py` without changing any test logic — the tests
are data-driven.

## Code change that enabled the benchmark

`select_revision_questions` was extracted from `Pipeline.run` into a pure,
module-level function (`backend/app/services/pipeline.py`) so the "exactly three
revision questions" contract is independently testable. Behavior is unchanged
(same selection: first, middle, last subtopic by index).

## Results

- Benchmark suite: **20 passed** (`tests/test_teacher_benchmark.py`).
- Full backend suite: **359 passed, 5 skipped** (baseline before benchmark: 336).
- The 2 skips are pre-existing Noto-font PDF tests, unrelated to this benchmark.

## How to run

```bash
cd backend
python -m pytest tests/test_teacher_benchmark.py -q
```
