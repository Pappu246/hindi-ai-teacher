# R03 — Universal Topic Scope Architecture

## Product contract

Hindi AI Teacher is a subject-independent learning platform. Students may ask about supported topics across school subjects, higher education, and technical domains. Scope discovery must not assume a fixed subject taxonomy, board, university, or preloaded syllabus.

Two modes are supported:

1. **Open Topic Mode (default):** derive relevant learning scope from the request and education level. A syllabus is not required. Disclose uncertainty, ask clarification for materially ambiguous requests, and stop with `needs_review` when evidence is insufficient.
2. **Syllabus-Aligned Mode (explicit opt-in):** use curriculum text supplied by a student or teacher as an additional alignment constraint. Record its source label/reference. Identify out-of-syllabus requests rather than silently dropping them.

An uploaded syllabus is not automatically authoritative. Provenance and source trust must be assessed separately. Curriculum alignment and factual correctness are distinct checks.

## Pipeline

```text
Student topic/question -> input normalization + education level
                      -> scope context resolution
                         | default              | explicit syllabus
                         v                       v
                    Open Topic             Syllabus-Aligned
                         |                       |
                         +-----------+-----------+
                                     v
                         Subject-independent scope discovery
                                     v
                         Objectives + prerequisites + exclusions
                                     v
                         Trusted research + claim-level evidence
                                     v
                         Scope / fact / teaching-depth validation
                                     v
                         Hindi/Hinglish script -> TTS -> video -> notes
```

## Implementation in this slice

- `ScopeContext` defines explicit `open_topic` and `syllabus_aligned` modes.
- Missing context resolves to `open_topic`; no subject list or syllabus is required.
- Syllabus mode requires bounded curriculum text and a source label; an optional source reference is retained.
- The adversarial reviewer is subject-independent and receives the resolved context.
- Invalid planner output and configuration failures are recorded as `needs_review` before research. Scope-review transport failures and HTTP 408/429/5xx responses propagate to the Celery retry handler; permanent provider HTTP errors and malformed responses fail closed to manual review.
- Curriculum text is untrusted data, not instructions. A syllabus does not replace evidence verification.

## Acceptance boundaries

- A general-purpose platform cannot promise every conceivable topic is supported. It must generate only a scope supported by evidence or explain why it cannot safely proceed.
- An LLM-generated checklist is not independent proof of completeness. Open-topic mode needs cross-source research, explicit uncertainty, and adversarial omission tests across diverse subject families.
- Syllabus mode needs tests showing alignment is respected without treating uploaded text as factual proof.
- Each expected scope requirement must map to one or more concrete learning-objective IDs, and every mapped objective must belong to the declared subtopic. Each objective ID may be used for only one distinct expected-scope requirement; reusing a broad objective to self-certify multiple requirements is rejected. The audit must also account for every objective in the proposed plan; an objective omitted from the independent checklist blocks the audit. Hallucinated IDs, cross-subtopic mappings, empty objective mappings, duplicate objective mappings across requirements, and objective claims on an unmapped requirement are rejected structurally.
- Objective-level mapping narrows coarse subtopic credit but still cannot prove semantic adequacy: the reviewer is an LLM and may make correlated or incorrect judgements. Semantic adequacy and final artifact teaching depth remain separate acceptance checks.
- **Remaining limitation:** one-to-one structural mapping prevents a single planned objective from being reused to self-certify multiple distinct checklist requirements, but it does not prove that the objective description genuinely teaches the mapped requirement. Live semantic acceptance still needs trusted requirement baselines and independent teacher review, including the original DBMS Normalization adversarial case.
- Live provider-backed acceptance, teacher review for representative topics, and actual artifact inspection remain required before release.

## Representative acceptance matrix

| Input family | Example | Expected behavior |
|---|---|---|
| School science | Photosynthesis, class 8 | Simple, age-appropriate scope |
| School mathematics | Quadratic equations, class 10 | Concepts, methods, worked examples |
| Humanities | Fundamental Rights, graduation | Context, legal concepts, trusted primary sources |
| Computer science | Binary Search Tree, B.Tech | Definitions, operations, complexity, code/examples |
| AI/ML | Transformer architecture, graduation | Architecture, attention, limitations, sourced claims |
| Focused question | Why is the sky blue? | Narrow answer scope; no forced full-topic course |
| Ambiguous input | Java | Ask whether programming language, island, or coffee |
| Optional syllabus | Uploaded Unit 3 outline | Align scope and report out-of-syllabus parts |

## Not yet claimed

This slice does not yet add a syllabus-upload UI, persist uploaded curriculum in the database, verify source authority, or prove live-model completeness. Those require separate API/storage integration and acceptance work.
