# Claim-Level Fact Checking

## Pipeline

```text
Generated scene-wise script
        |
        v
Atomic claim extraction (verbatim scene substring)
        |
        v
Evidence verification against retrieved source passages
        |
        v
Source-by-source citation assessment
        |
        v
Supported / Unsupported / Needs More Evidence
        |
        v
Remove non-supported claims from publishable narration
        |
        v
Fact-check report + filtered script
```

## Verdict policy

- **Supported**: at least one supplied source directly supports the complete claim, and a source-specific supporting excerpt is returned.
- **Unsupported**: supplied evidence directly contradicts the claim or demonstrates it is false.
- **Needs More Evidence**: evidence is absent, indirect, ambiguous, weak, or conflicting. Lack of evidence alone is not proof of falsehood.

A claim is never considered supported merely because the model assigned that label. Its citation IDs must exist in the retrieved evidence set and include a source-specific supporting excerpt. Unknown IDs, missing verdicts, duplicate IDs, or claim-to-script alignment problems create citation/report issues and fail closed.

## Contradictory evidence policy (R05)

Two deterministic guards run after per-source excerpt validation, so a disputed claim can never be published as Supported:

1. **Disputed citation**: a `citation_assessment` with `supports_claim=false` whose `evidence_excerpt` is verbatim in that source's retrieved text means the verifier recorded evidence against the claim. The claim is downgraded to Needs More Evidence and removed from the narration.
2. **Cross-source numeric conflict**: when two or more valid supporting excerpts state different exact values for the same unit (for example `365 दिन` versus `366 दिन`) without contextual qualifiers (averages, approximations, extrema, leap years, explicit years or dates), `app/services/evidence_conflict.py` reports the conflict, the claim is downgraded, and the reason names both source IDs.

Both guards preserve full provenance: every original `citation_assessment` stays in the report with empty publishable `citation_ids`, and the run status becomes `needs_review` so the pipeline blocks TTS and rendering.

### Scope and honest limitations

This is bounded lexical checking, not general natural-language inference. It does **not** detect: polarity or causal-direction contradictions ("increases" versus "decreases"), contradictions expressed in different units, entity-substitution false-support (source A about entity X cited for entity Y), or paraphrased disagreement. Values that differ at the stated precision without qualifiers fail closed to review even when the difference might be rounding. Excerpt budgets (4000 characters, 32 numbers, 64-digit literals) fail closed. None of these checks proves evidence agreement; a `None` result is only the absence of a bounded negative finding.

## Removal policy

Unsupported claims are removed from the publishable narration. Needs More Evidence claims are also withheld from the publishable script because they are not verified; they remain visible in the report for review. If an extracted claim cannot be aligned to its exact narration substring, the service refuses to certify the output and removes the affected scene narration.

## Persistence

`FactCheckingService.verify_and_save(pool, generation_job_id, script, evidence_sources)` stores the report and filtered script in `fact_check_results`. Apply migration `0003_fact_check_results.sql` after migrations 0001 and 0002. The table has RLS read access scoped to the owner of the generation job.

## Evaluation

Run `cd backend && pytest tests/test_fact_checking.py tests/test_evidence_conflict.py`. Tests cover exact claim extraction schema, supported and unsupported claims, needs-more-evidence filtering, citation ID accuracy, missing verdicts, two-stage model flow, alignment failure, and missing credentials. `tests/test_evidence_conflict.py` adds adversarial coverage for contradictory supporting excerpts, disputed `supports_claim=false` assessments, contextual-qualifier preservation, Devanagari numerals, budget overruns, and a verifier asserting Supported despite conflicting sources.

## Important limitation

This is an LLM-assisted verification layer, not a mathematical proof of truth. It checks model verdicts against supplied passages and citation identity, but cannot independently guarantee source authenticity or perfect semantic entailment. A separate independent-source policy and human review are appropriate for high-impact topics. The integrated Celery pipeline checkpoints per-subtopic reports and adds a full-narration span gate plus semantic coverage checks; standalone legacy filtering remains available. See architecture.md for conservative over-blocking limitations.
