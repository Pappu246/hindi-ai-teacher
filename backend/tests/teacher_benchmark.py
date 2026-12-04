"""Teacher-reviewed benchmark scenarios for the deterministic correctness gates.

Each scenario is a lesson reviewed by a teacher. A teacher annotated the expected
outcome for each deterministic gate. The tests in ``test_teacher_benchmark.py``
assert the gates reproduce those teacher-approved outcomes. This is a
**provider-free** benchmark: it exercises the deterministic positive/negative
gates (fact-check guards, delivery gate, coverage, scope validation, math
guards, question selection) against teacher-approved fixtures, NOT a live model.

Honest boundary
---------------
Only expectations the deterministic gates can enforce are in this benchmark.
Semantic properties that remain LLM-bound (R02 teaching depth, R03 completeness
claim, R05 broad entailment) are NOT claimed as deterministically tested here.
Scenarios are data-driven so a teacher can extend the benchmark by adding a
scenario without touching logic.
"""
from __future__ import annotations

# ---------------------------------------------------------------------------
# Scenario 1 — Science: चंद्रग्रहण (Lunar Eclipse), class 10
# Teacher review: the correct numeric astronomy fact backed by matching evidence
# must pass; the same claim with a contradictory value in the evidence must be
# rejected by the numeric claim-vs-evidence guard (R05/R06).
# ---------------------------------------------------------------------------
SCIENCE_TOPIC = "चंद्रग्रहण"
SCIENCE_LEVEL = "class_9_10"
SCIENCE_CLAIM = "सूर्य से चंद्रमा की औसत दूरी 384400 किलोमीटर है।"
SCIENCE_EVIDENCE_MATCH = (
    "सूर्य से चंद्रमा की औसत दूरी 384400 किलोमीटर है और यहקבוע है।"
)
SCIENCE_EVIDENCE_CONTRADICT = (
    "सूर्य से चंद्रमा की औसत दूरी 284000 किलोमीटर है।"
)
# Teacher expectations.
SCIENCE_MATCH_PASSES = True
SCIENCE_CONTRADICT_REJECTED = True

# ---------------------------------------------------------------------------
# Scenario 2 — Math: त्रिभुज का क्षेत्रफल (Area of a triangle), class 9
# Teacher review: a correct numeric area formula passes the arithmetic gate; a
# wrong numeric area is rejected; a symbolic formula fails closed to independent
# review (it cannot be auto-verified).
# ---------------------------------------------------------------------------
MATH_TOPIC = "त्रिभुज का क्षेत्रफल"
MATH_LEVEL = "class_9_10"
MATH_CORRECT_FORMULA = "<formula> 6 = 0.5 * 4 * 3 </formula>"
MATH_WRONG_FORMULA = "<formula> 7 = 0.5 * 4 * 3 </formula>"
MATH_SYMBOLIC_FORMULA = "<formula> A = 0.5 * b * h </formula>"
MATH_CORRECT_PASSES = True
MATH_WRONG_REJECTED = True
MATH_SYMBOLIC_REQUIRES_REVIEW = True

# ---------------------------------------------------------------------------
# Scenario 3 — History: मंगोल साम्राज्य (Mongol Empire), class 7
# Teacher review: scope validation requires every subtopic to carry a
# teachable-core objective (the structural minimum for R03); a subtopic with no
# objective must be rejected before any model call.
# ---------------------------------------------------------------------------
HISTORY_TOPIC = "मंगोल साम्राज्य"
HISTORY_LEVEL = "class_6_8"
HISTORY_VALID_SUBTOPIC_ID = "sub-1"
HISTORY_VALID_OBJECTIVE_ID = "obj-1"
# Teacher expectation: an objective-less subtopic fails structural scope validation.
HISTORY_NO_OBJECTIVE_REJECTED = True

# ---------------------------------------------------------------------------
# Scenario 4 — Delivery & coverage integrity (cross-subject)
# Teacher review: a fully verified narration passes the delivery gate; narration
# left unverified by claim extraction must be blocked. Identical explanation
# reused across subtopics must be marked partial (R04).
# ---------------------------------------------------------------------------
DELIVERY_VERIFIED_NARRATION = "सूर्य और चंद्रमा के बीच पृथ्वी आता है, इसलिए चंद्रग्रहण होता है।"
DELIVERY_UNVERIFIED_NARRATION = "पृथ्वी वायुमंडल में ध्वनि उत्पन्न करती है, जो अकित नहीं है।"
DELIVERY_VERIFIED_MUST_PASS = True
DELIVERY_UNVERIFIED_MUST_BLOCK = True

COVERAGE_DISTINCT_EXPLANATION_A = "त्रिभुज का क्षेत्रफल मूल और Höhe के गुणनफल के आधे के बराबर होता है।"
COVERAGE_DISTINCT_EXPLANATION_B = "चंद्रग्रहण में पृथ्वी के बीच आने से चंद्रमा की परछाई पड़ती है।"
COVERAGE_REUSED_EXPLANATION = COVERAGE_DISTINCT_EXPLANATION_A
COVERAGE_DISTINCT_MUST_PASS = True
COVERAGE_REUSED_MUST_BE_PARTIAL = True

# ---------------------------------------------------------------------------
# Scenario 5 — Exactly three revision questions (delivery contract)
# Teacher review: the final combined lesson must carry exactly 3 revision
# questions regardless of how many subtopics contributed candidates.
# ---------------------------------------------------------------------------
REVISION_QUESTION_COUNT = 3


# ---------------------------------------------------------------------------
# Scenario 6 — Language mode policy (F-04)
# Teacher review: each language mode must produce its intended policy; an
# unknown mode must be rejected before any model call.
# ---------------------------------------------------------------------------
LANGUAGE_MODE_TOPIC = "Photosynthesis"
LANGUAGE_MODE_LEVEL = "class_9_10"
LANGUAGE_MODE_HI_EXPLANATION = "explanation_language == Hindi"
LANGUAGE_MODE_HINGLISH_EXPLANATION = "explanation_language == Hinglish"
LANGUAGE_MODE_HI_EN_KEEP_DEFAULT = True
LANGUAGE_MODE_UNKNOWN_REJECTED = True

# ---------------------------------------------------------------------------
# Scenario 7 — Citation provenance (cross-subject)
# Teacher review: a claim citing a source ID not present in the evidence must be
# rejected; only grounded citations may be published.
# ---------------------------------------------------------------------------
CITATION_CLAIM = "पौधे प्रकाश ऊर्जा का उपयोग करके भोजन बनाते हैं।"
CITATION_EVIDENCE = "पौधे प्रकाश ऊर्जा का उपयोग करके भोजन बनाते हैं।"
CITATION_UNKNOWN_SOURCE_REJECTED = True
CITATION_GROUNDED_PASSES = True
