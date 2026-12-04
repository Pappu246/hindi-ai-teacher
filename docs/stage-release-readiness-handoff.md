# Stage 1 + Stage 2 — Release-readiness handoff

> Session branch `arena/b5a2fe22-hindi-ai-teacher`. This document consolidates the
> work done across Stage 1 (infrastructure/security) and Stage 2 (education &
> AI correctness) into a single handoff: what was changed, the independently
> re-run verification evidence, what is verified vs. unverified, and the release
> decision. Date: 2026-12-03.

**Workflow constraints respected throughout:** existing project (no rebuild from
scratch); all work on the session branch only; nothing merged to `main`, no force
push, no PR update/merge, no deploy, no migration, no branch deletion, no reset.
Every important change carries a regression test; no existing test was weakened to
make CI pass. Mocked/local checks are never presented as real infrastructure
verification.

## Commits (all pushed to the session branch, tip `7771c48`)

| Commit | Stage | Content |
|---|---|---|
| `5c550dc` | 1 | fix(deps): override `ws` to patched 8.23.1 in renderer |
| `221c71f` | 1 | feat: quotas, deletion, research, formula, API hardening (+24 tests) |
| `7fa3a84` | 1 | fix(security): non-root Dockerfiles + Chromium container flags |
| `75881cc` | 2 | feat: `language_mode` end-to-end + numeric claim-vs-evidence guard (F-04, R05/R06) |
| `563fe27` | 2 | feat: fail-closed symbolic/unit-formula guard (R06) |
| `5e79196` | 2 | fix: re-check symbolic guard at the delivery gate |
| `d959396` | 2 | docs: Stage 2 education-correctness audit |
| `9ab3535` | 2 | docs: delivery-gate note + updated evidence |
| `d6d44ff` | 2 | docs: R01–R12 re-validation + end-to-end workflow trace |
| `9c6bcd8` | 2 | docs: security audit (secrets, auth, authz, injection) |
| `7771c48` | 2 | feat: teacher-reviewed provider-free correctness benchmark |

Nothing merged to `main`. Remote tip independently confirmed via `git ls-remote`.

## Stage 1 — Infrastructure / security

- **F-02, F-03, F-10, F-11, F-12**: quotas, deletion, research, formula, API
  hardening, non-root runtime containers, patched `ws` override.
- **M-02**: `<formula>` tags in the teacher prompt (two byte-identical copies kept in
  sync; a test enforces this).
- **A-04**: topic history endpoint.
- Verified: backend suite grew 286 → 310 passed (2 skips), frontend lint/tsc/build
  PASS, renderer contract 5/5, frontend + renderer npm audit 0 vulns, pip-audit 0
  vulns (canonical install path), `git diff --check` clean, `compileall` OK.

## Stage 2 — Education & AI correctness

Detailed in [`stage2-education-correctness.md`](stage2-education-correctness.md).
Summary of the deterministic gates added:

- **F-04** `language_mode` (`hi-en` / `hi` / `hinglish`) is now actually applied
  end-to-end (policy computed through `apply_language_mode`, validated on
  `GeneratedScript`, threaded through the pipeline incl. cache key). Default `hi-en`
  preserves prior behaviour.
- **R05/R06 numeric guard**: a `Supported` claim stating a quantity (value + unit) is
  downgraded when that value is absent from every valid supporting excerpt. Bounded,
  no eval/model calls.
- **R06 symbolic-formula guard**: `<formula>`-tagged non-numeric equalities fail
  closed to independent mathematical review; also re-checked at the delivery gate so
  a cached `Supported` verdict cannot bypass it.
- **Teacher-reviewed benchmark** (`docs/teacher-reviewed-benchmark.md`): a
  provider-free set of teacher-reviewed lesson scenarios validated against the
  deterministic gates (numeric fact-vs-evidence, formula guards, scope structural
  minimum, delivery gate, coverage reuse, exactly-3-questions contract). 14 tests.
  Honestly scoped to deterministic enforcement; LLM-bound properties are not
  claimed as tested.

## Verification evidence (re-run on committed tip `7771c48`, not inherited)

| Check | Tool | Result |
|---|---|---|
| Backend test suite | `pytest` | **350 passed, 2 skipped** (skips = Noto-font PDF tests, pre-existing) |
| Backend static | `compileall` | OK |
| Whitespace | `git diff --check` | clean |
| Frontend lint | `npm run lint` | clean |
| Frontend build | `npm run build` | compiled + TypeScript + static pages OK |
| Frontend deps | `npm audit` | 0 vulnerabilities |
| Renderer contract | `npm run test:contract` | 5/5 passed |
| Renderer deps | `npm audit` | 0 vulnerabilities |
| Backend deps | `pip-audit` (canonical path) | 0 vulnerabilities |

### Note on the `setuptools` finding
A local-only `pip-audit` run flagged `setuptools 66.1.1` (7 advisories). This is a
**local test-venv artifact**: that venv was built from `requirements.txt` alone,
without `build-requirements.txt`. `build-requirements.txt` already pins
`setuptools>=84.1,<85`; the Docker images install it first. Re-running on the
canonical install path (build-requirements + requirements) upgrades setuptools to
**84.2.1** and reports **0 vulnerabilities**. No application or image code change was
needed.

## Verified vs. unverified

**Verified (deterministic / locally reproducible):**
- F-02, F-03, F-04, F-07, F-08, F-10, F-11, F-12, F-16, F-18, A-04, M-02.
- R04 (exact-duplication), R06 numeric + symbolic guards, R05 numeric-value guard.
- Frontend build/lint, renderer contracts, dependency audits (npm + pip, canonical).

**Suspected / LLM-bound (negative gates added, not deterministically solved):**
- R02 teaching depth, R03 scope self-certification, R05 broad entailment.

**Unverified (blocked on live infrastructure — explicitly not claimed as verified):**
- Live provider lessons (OpenAI content/fact-check), Sarvam TTS pronunciation,
  subtitle/audio sync, real PDF lessons, Postgres advisory-lock concurrency under
  load, Storage deletion/CORS, worker crash-recovery, Docker non-root runtime
  behaviour, staging/production acceptance.

## Prepared next phase: live-infrastructure verification

The 8 currently-unverified items and the MVP acceptance are prepared for the
live phase in [`live-verification-runbook.md`](live-verification-runbook.md):
each item has prerequisites, an exact command, pass criteria, fail/triage, and
risk notes, plus an outcome log and release gate. Executable env-guarded
harnesses (`backend/tests/test_live_verification.py`) run the provider,
TTS, and Postgres-concurrency items against real infra and skip with a
`BLOCKED` reason when infra is absent (353 passed, 5 skipped locally). A
staging deploy is prepared in [`staging-deployment-checklist.md`](staging-deployment-checklist.md)
(prerequisites, infra/DB, build & deploy, configuration, smoke checks mapped to
the runbook, rollback, security pre-flight, go-live gate), plus an end-to-end
MVP deliverable-contract test through the real pipeline code
(`backend/tests/test_mvp_deliverable_contract.py`).

## Release decision

**Not ready for merge/deploy.** The deterministic correctness and security gates are
hardened and regression-covered on the session branch, but:
1. The R02/R03/R05 semantic checks remain LLM-bound and were not independently
   proven against a live provider.
2. All live-infrastructure paths (providers, Postgres, Storage, TTS, renderer
   runtime, worker recovery) remain unverified — no staging acceptance has been run.

Recommended next steps before any merge: run a provider-backed end-to-end lesson
against a real backend, exercise Postgres concurrency and Storage/CORS, and perform
staging acceptance. These require infrastructure access outside this sandbox and
explicit user authorization to merge/deploy.
