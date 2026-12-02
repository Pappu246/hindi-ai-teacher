# R03 — Independent Topic Scope Validation

## Gate placement
The pipeline validates the generated plan immediately after planning and before research. Deterministic checks run on every execution, including plan-cache hits. The separately prompted audit is cached against a fingerprint containing the review version, requested topic, education level, and full plan. Cached audit identity, schema, references, and findings are revalidated before use.

The audit is stored in the existing pipeline checkpoint store and copied into job progress with the plan and gate status. A failed or malformed audit moves the job to `needs_review` and blocks research, TTS, and rendering. No schema migration is required.

## Deterministic checks
The gate enforces the strict existing topic-plan schema, strict audit field types with unknown fields forbidden, exact topic and education-level identity, unique IDs, non-empty research queries, usable objectives, and normalized exact-title exclusion contradictions (including explicit exclusion prefixes). It deliberately avoids broad substring matching because benign exclusions such as "advanced implementation optimizations for binary search" must not be rejected merely for mentioning the topic.

R03 currently supports at most 75 planned subtopics and 75 expected-scope items. Because every planned subtopic must be represented in the audit, a plan above this limit is rejected before the reviewer API call. Increase the shared limit and its boundary tests together if larger curricula are required; this is a scope-review capacity limit, not a lesson-duration or scene-count limit.

Procedural and application-focused topics may use steps, application, code, examples, formulas, or derivations as their teachable core. A definition objective is not mandatory when inappropriate.

## Adversarial review
A separately prompted second pass first derives an expected-scope checklist from the requested topic and learner level without using the proposed plan as its outline. For each essential requirement, it records a rationale and maps the requirement to a supplied plan subtopic ID only when that subtopic genuinely teaches it. Unmapped requirements block the plan even if the reviewer omits a separate finding. Every planned subtopic must be represented by at least one expected-scope mapping, so the auditor cannot silently ignore a proposed subtopic; normalized duplicate checklist titles are rejected (including punctuation and underscore variants) so repeated labels cannot inflate apparent coverage. The pass also challenges exclusions hiding required material, missing prerequisites, objective gaps, and topic drift. Blocking findings prevent the lesson from proceeding. The validator hard-blocks omitted-subtopic, exclusion-conflict, missing-prerequisite, objective-gap, and topic-drift findings even when the reviewer labels them as warnings. Unknown finding or expected-scope subtopic references are rejected.

## Limitation
An independently prompted second LLM pass is **not independent proof** of semantic completeness. Its expected-scope checklist is still model-generated, not an authoritative syllabus or teacher-approved curriculum. Both passes may share training-data biases, knowledge gaps, incorrect assumptions, and correlated reasoning errors. This layer reduces omission risk but cannot guarantee that every relevant subtopic has been identified. Human review and external educational acceptance remain necessary for high-stakes curricula.

## Provider and test limitations
The scope reviewer currently uses the OpenAI Chat Completions interface. Unsupported content providers, missing credentials, malformed responses, and provider/network failures fail closed to needs_review before research. CI exercises the review request and blocking behavior with a mocked HTTP transport; it does not establish that a live model reliably derives a complete educational outline. Live provider-backed acceptance against teacher-approved topics remains untested.
