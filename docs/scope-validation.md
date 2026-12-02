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

## Known structural limitation — acceptance blocker
The deterministic validator proves only structural consistency of the review response. It checks that each non-null mapping references a known plan subtopic, that a complete audit has no unmapped expected-scope items, and that every planned subtopic ID appears in at least one mapping. It does **not** prove that the mapped subtopic's objectives or teaching content actually satisfy the requirement.

In particular, several distinct expected-scope requirements can map to the same generic subtopic ID. The current set-based `mapped_ids` check only ensures that every planned ID appears somewhere; it does not enforce semantic adequacy, requirement granularity, or a teacher-approved relationship between a requirement and the mapped objective. A reviewer can therefore return `complete=true` with many-to-one mappings that are structurally valid but educationally false. This is an unresolved R03 acceptance gap, not a behavior to treat as safe.

The repository currently contains an offline topic test matrix, not a teacher-approved curriculum contract. Its DBMS Normalization entry has six required concept groups, while the existing release-readiness audit calls for eleven DBMS learning areas. The matrix tests synthesize narration from the first alias in each group and explicitly do not establish semantic teaching completeness. It must not be promoted to an authoritative baseline without teacher approval and provenance.

To close this blocker, add a versioned, teacher-approved curriculum baseline with source/provenance, learner-level applicability, and per-requirement teaching criteria. Validate both the planned objectives and final lesson artifacts against that baseline. Add a regression where the eleven DBMS requirements are all mapped to one shallow subtopic and require rejection based on the approved criteria; do not substitute a generic one-to-one mapping rule, because one well-designed subtopic may legitimately teach multiple related requirements.

## Limitation
An independently prompted second LLM pass is **not independent proof** of semantic completeness. Its expected-scope checklist is still model-generated, not an authoritative syllabus or teacher-approved curriculum. Both passes may share training-data biases, knowledge gaps, incorrect assumptions, and correlated reasoning errors. This layer reduces omission risk but cannot guarantee that every relevant subtopic has been identified. Human review and external educational acceptance remain necessary for high-stakes curricula.

## Provider and test limitations
The scope reviewer currently uses the OpenAI Chat Completions interface. Unsupported content providers, missing credentials, malformed responses, and provider/network failures fail closed to needs_review before research. CI exercises the review request and blocking behavior with a mocked HTTP transport; it does not establish that a live model reliably derives a complete educational outline. Live provider-backed acceptance against teacher-approved topics remains untested.
