# R03 — Independent Topic Scope Validation

## Gate placement
The pipeline validates the generated plan immediately after planning and before research. Deterministic checks run on every execution, including plan-cache hits. The separately prompted audit is cached against a fingerprint containing the review version, requested topic, education level, and full plan. Cached audit identity, schema, references, and findings are revalidated before use.

The audit is stored in the existing pipeline checkpoint store and copied into job progress with the plan and gate status. A failed or malformed audit moves the job to `needs_review` and blocks research, TTS, and rendering. No schema migration is required.

## Deterministic checks
The gate enforces the strict existing topic-plan schema, exact topic and education-level identity, unique IDs, non-empty research queries, usable objectives, and narrow exclusion contradictions. It does not treat keyword overlap as semantic proof.

Procedural and application-focused topics may use steps, application, code, examples, formulas, or derivations as their teachable core. A definition objective is not mandatory when inappropriate.

## Adversarial review
A separately prompted second pass challenges omitted core subtopics, exclusions hiding required material, missing prerequisites, objective gaps, and topic drift. Blocking findings prevent the lesson from proceeding. The validator also hard-blocks omitted-subtopic, exclusion-conflict, missing-prerequisite, objective-gap, and topic-drift findings even when the reviewer labels them as warnings. References to unknown subtopic IDs are rejected.

## Limitation
An independently prompted second LLM pass is **not independent proof** of semantic completeness. Both passes may share training-data biases, knowledge gaps, incorrect assumptions, and correlated reasoning errors. This layer reduces omission risk but cannot guarantee that every relevant subtopic has been identified. Human review and external educational acceptance remain necessary for high-stakes curricula.
