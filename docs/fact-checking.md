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

## Removal policy

Unsupported claims are removed from the publishable narration. Needs More Evidence claims are also withheld from the publishable script because they are not verified; they remain visible in the report for review. If an extracted claim cannot be aligned to its exact narration substring, the service refuses to certify the output and removes the affected scene narration.

## Persistence

`FactCheckingService.verify_and_save(pool, generation_job_id, script, evidence_sources)` stores the report and filtered script in `fact_check_results`. Apply migration `0003_fact_check_results.sql` after migrations 0001 and 0002. The table has RLS read access scoped to the owner of the generation job.

## Evaluation

Run `cd backend && pytest tests/test_fact_checking.py`. Tests cover exact claim extraction schema, supported and unsupported claims, needs-more-evidence filtering, citation ID accuracy, missing verdicts, two-stage model flow, alignment failure, and missing credentials.

## Important limitation

This is an LLM-assisted verification layer, not a mathematical proof of truth. It checks model verdicts against supplied passages and citation identity, but cannot independently guarantee source authenticity or perfect semantic entailment. A separate independent-source policy and human review are appropriate for high-impact topics. The integrated Celery pipeline checkpoints per-subtopic reports and adds a full-narration span gate plus semantic coverage checks; standalone legacy filtering remains available. See architecture.md for conservative over-blocking limitations.
