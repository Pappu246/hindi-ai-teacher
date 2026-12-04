"""Teacher-reviewed benchmark: deterministic gates must reproduce teacher-approved outcomes.

Runs the scenarios defined in ``teacher_benchmark.py`` through the real
deterministic gates (no live model). Positive cases must pass; teacher-flagged
negative cases must be rejected. See ``teacher_benchmark.py`` for the review
convention and the honest LLM-bound boundary.
"""
import pytest

from app.services.arithmetic import numeric_equality_issue, symbolic_formula_issue
from app.services.coverage import coverage_report
from app.services.fact_checking import (
    ClaimVerdict,
    CitationAssessment,
    ExtractedClaim,
    _apply_verdicts,
)
from app.services.content import apply_language_mode, get_language_policy
from app.services.numeric_entailment import numeric_claim_disagreement
from app.services.pipeline import require_verified_narration, NeedsReview, select_revision_questions
from app.services.scope_review import ScopeReviewService, ScopeValidationError

from tests.teacher_benchmark import (
    COVERAGE_DISTINCT_EXPLANATION_A,
    COVERAGE_DISTINCT_EXPLANATION_B,
    COVERAGE_REUSED_EXPLANATION,
    DELIVERY_UNVERIFIED_MUST_BLOCK,
    DELIVERY_UNVERIFIED_NARRATION,
    DELIVERY_VERIFIED_MUST_PASS,
    DELIVERY_VERIFIED_NARRATION,
    HISTORY_LEVEL,
    HISTORY_NO_OBJECTIVE_REJECTED,
    HISTORY_TOPIC,
    HISTORY_VALID_OBJECTIVE_ID,
    HISTORY_VALID_SUBTOPIC_ID,
    MATH_CORRECT_FORMULA,
    MATH_CORRECT_PASSES,
    MATH_LEVEL,
    MATH_SYMBOLIC_FORMULA,
    MATH_SYMBOLIC_REQUIRES_REVIEW,
    MATH_TOPIC,
    MATH_WRONG_FORMULA,
    MATH_WRONG_REJECTED,
    REVISION_QUESTION_COUNT,
    LANGUAGE_MODE_HI_EN_KEEP_DEFAULT,
    LANGUAGE_MODE_HI_EXPLANATION,
    LANGUAGE_MODE_HINGLISH_EXPLANATION,
    LANGUAGE_MODE_LEVEL,
    LANGUAGE_MODE_UNKNOWN_REJECTED,
    CITATION_CLAIM,
    CITATION_EVIDENCE,
    CITATION_GROUNDED_PASSES,
    CITATION_UNKNOWN_SOURCE_REJECTED,
    SCIENCE_CLAIM,
    SCIENCE_CONTRADICT_REJECTED,
    SCIENCE_EVIDENCE_CONTRADICT,
    SCIENCE_EVIDENCE_MATCH,
    SCIENCE_LEVEL,
    SCIENCE_MATCH_PASSES,
    SCIENCE_TOPIC,
)


# --- helpers -----------------------------------------------------------------

def _sources(evidence: str) -> dict:
    return {
        "src-1": {
            "source_id": "src-1",
            "title": "Teacher-reviewed reference",
            "url": "https://example.edu/ref",
            "publisher": "Trusted",
            "evidence": evidence,
        }
    }


def _run_fact_check(claim_text: str, evidence: str):
    script = {"scenes": [{"scene_number": 1, "narration": claim_text}]}
    verdict = ClaimVerdict(
        claim_id="C1",
        status="Supported",
        reason="Teacher-reviewed verdict fixture",
        citation_assessments=[
            CitationAssessment(source_id="src-1", supports_claim=True, evidence_excerpt=evidence)
        ],
    )
    return _apply_verdicts(
        script,
        [ExtractedClaim(claim_id="C1", scene_number=1, exact_text=claim_text)],
        [verdict],
        _sources(evidence),
    )


def _section(subtopic_id: str, narration: str, complete: bool = True) -> dict:
    return {
        "coverage": {"subtopic_id": subtopic_id, "complete": complete, "assessments": []},
        "script": {"scenes": [{"scene_number": 1, "narration": narration}]},
        "verification": {
            "claims": [
                {
                    "claim_id": f"c-{subtopic_id}",
                    "scene_number": 1,
                    "claim_text": narration,
                    "status": "Supported",
                    "citation_ids": ["src-1"],
                }
            ]
        },
    }


def _plan(*subtopics: dict) -> dict:
    return {
        "topic": HISTORY_TOPIC,
        "education_level": HISTORY_LEVEL,
        "scope": "Teacher-reviewed full conceptual scope for the lesson.",
        "subtopics": list(subtopics),
        "exclusions": [],
    }


def _valid_subtopic() -> dict:
    return {
        "id": HISTORY_VALID_SUBTOPIC_ID,
        "title": "मंगोलों का उत्थान",
        "objectives": [{"id": HISTORY_VALID_OBJECTIVE_ID, "description": "मंगोल साम्राज्य के उत्थान को समझना", "kind": "concept"}],
        "research_queries": ["मंगोल साम्राज्य का उत्थान"],
    }


# --- Scenario 1: Science numeric fact-vs-evidence --------------------------

def test_science_matching_evidence_passes_numeric_guard():
    assert SCIENCE_MATCH_PASSES
    result = _run_fact_check(SCIENCE_CLAIM, SCIENCE_EVIDENCE_MATCH)
    assert result.claims[0]["status"] == "Supported"
    assert result.status == "passed"


def test_science_contradicting_value_is_rejected_by_numeric_guard():
    assert SCIENCE_CONTRADICT_REJECTED
    result = _run_fact_check(SCIENCE_CLAIM, SCIENCE_EVIDENCE_CONTRADICT)
    assert result.claims[0]["status"] == "Needs More Evidence"
    assert "384400" in result.claims[0]["reason"]
    assert result.script["scenes"] == []


def test_science_numeric_guard_direct():
    assert numeric_claim_disagreement(SCIENCE_CLAIM, [SCIENCE_EVIDENCE_MATCH]) is None
    assert numeric_claim_disagreement(SCIENCE_CLAIM, [SCIENCE_EVIDENCE_CONTRADICT]) is not None


# --- Scenario 2: Math formula guards ----------------------------------------

def test_math_correct_formula_passes():
    assert MATH_CORRECT_PASSES
    assert numeric_equality_issue(MATH_CORRECT_FORMULA) is None


def test_math_wrong_formula_rejected():
    assert MATH_WRONG_REJECTED
    assert numeric_equality_issue(MATH_WRONG_FORMULA)


def test_math_symbolic_formula_requires_review():
    assert MATH_SYMBOLIC_REQUIRES_REVIEW
    assert symbolic_formula_issue(MATH_SYMBOLIC_FORMULA)


def test_math_wrong_formula_blocked_in_fact_check():
    result = _run_fact_check(MATH_WRONG_FORMULA, MATH_WRONG_FORMULA)
    # Teacher expectation: the false formula is rejected and removed from the
    # publishable narration (arithmetic rejection -> removal, not a full pass).
    assert result.claims[0]["status"] == "Needs More Evidence"
    assert result.script["scenes"] == []
    assert result.status != "passed"


# --- Scenario 3: History scope structural minimum ---------------------------

def test_history_valid_plan_passes_validate_plan():
    plan = _plan(_valid_subtopic())
    ScopeReviewService.validate_plan(HISTORY_TOPIC, HISTORY_LEVEL, plan)


def test_history_subtopic_without_objective_is_rejected():
    assert HISTORY_NO_OBJECTIVE_REJECTED
    bad = _valid_subtopic()
    bad["objectives"] = []
    plan = _plan(bad)
    with pytest.raises(ScopeValidationError):
        ScopeReviewService.validate_plan(HISTORY_TOPIC, HISTORY_LEVEL, plan)


# --- Scenario 4: Delivery gate + coverage integrity --------------------------

def test_delivery_verified_narration_passes():
    assert DELIVERY_VERIFIED_MUST_PASS
    script = {"scenes": [{"scene_number": 1, "narration": DELIVERY_VERIFIED_NARRATION}]}
    verification = {
        "status": "passed",
        "citation_accuracy": True,
        "claims": [
            {"claim_id": "c1", "scene_number": 1, "claim_text": DELIVERY_VERIFIED_NARRATION,
             "status": "Supported", "citation_ids": ["src"]}
        ],
        "script": {"scenes": [{"scene_number": 1, "narration": DELIVERY_VERIFIED_NARRATION}]},
    }
    require_verified_narration(script, verification)


def test_delivery_unverified_narration_is_blocked():
    assert DELIVERY_UNVERIFIED_MUST_BLOCK
    script = {"scenes": [{"scene_number": 1, "narration": DELIVERY_UNVERIFIED_NARRATION}]}
    verification = {"status": "passed", "citation_accuracy": True, "claims": [], "script": {"scenes": []}}
    with pytest.raises(NeedsReview):
        require_verified_narration(script, verification)


def test_coverage_distinct_explanations_pass():
    plan = _plan(
        {"id": "s1", "title": "A", "objectives": [{"id": "o1", "description": "explain area"}], "research_queries": ["q1"]},
        {"id": "s2", "title": "B", "objectives": [{"id": "o2", "description": "explain eclipse"}], "research_queries": ["q2"]},
    )
    sections = [_section("s1", COVERAGE_DISTINCT_EXPLANATION_A), _section("s2", COVERAGE_DISTINCT_EXPLANATION_B)]
    report = coverage_report(plan, sections)
    assert report["complete"] is True
    assert report["repeated_subtopics"] == []


def test_coverage_reused_explanation_is_partial():
    plan = _plan(
        {"id": "s1", "title": "A", "objectives": [{"id": "o1", "description": "explain area"}], "research_queries": ["q1"]},
        {"id": "s2", "title": "B", "objectives": [{"id": "o2", "description": "explain area again"}], "research_queries": ["q2"]},
    )
    sections = [
        _section("s1", COVERAGE_REUSED_EXPLANATION),
        _section("s2", COVERAGE_REUSED_EXPLANATION),
    ]
    report = coverage_report(plan, sections)
    assert report["complete"] is False
    assert set(report["repeated_subtopics"]) == {"s1", "s2"}


# --- Scenario 5: Exactly three revision questions ---------------------------

def test_selects_exactly_three_revision_questions():
    sections = []
    for i in range(4):
        sections.append({
            "script": {
                "revision_questions": [
                    {"question": f"sub{i}-q{j}", "answer": f"a{i}{j}", "explanation": f"e{i}{j}"}
                    for j in range(3)
                ]
            }
        })
    selected = select_revision_questions(sections)
    assert len(selected) == REVISION_QUESTION_COUNT
    # Selection must be spread across the lesson (distinct subtopics when possible).
    assert len({q["question"] for q in selected}) == REVISION_QUESTION_COUNT


# --- Scenario 6: Language mode policy (F-04) -------------------------------

def test_language_mode_hi_produces_hindi_explanation():
    policy = apply_language_mode(get_language_policy(LANGUAGE_MODE_LEVEL), "hi")
    assert policy.explanation_language.lower().startswith("hindi")


def test_language_mode_hinglish_produces_hinglish_explanation():
    policy = apply_language_mode(get_language_policy(LANGUAGE_MODE_LEVEL), "hinglish")
    assert policy.explanation_language.lower().startswith("hinglish")


def test_language_mode_hi_en_keeps_level_default():
    assert LANGUAGE_MODE_HI_EN_KEEP_DEFAULT
    default = get_language_policy(LANGUAGE_MODE_LEVEL)
    mode_policy = apply_language_mode(default, "hi-en")
    assert mode_policy.explanation_language == default.explanation_language


def test_language_mode_unknown_is_rejected():
    assert LANGUAGE_MODE_UNKNOWN_REJECTED
    try:
        apply_language_mode(get_language_policy(LANGUAGE_MODE_LEVEL), "klingon")
    except ValueError:
        return
    raise AssertionError("unknown language mode must raise ValueError")


# --- Scenario 7: Citation provenance ----------------------------------------

def test_grounded_citation_passes():
    assert CITATION_GROUNDED_PASSES
    result = _run_fact_check(CITATION_CLAIM, CITATION_EVIDENCE)
    assert result.claims[0]["status"] == "Supported"


def test_unknown_citation_source_is_rejected():
    assert CITATION_UNKNOWN_SOURCE_REJECTED
    script = {"scenes": [{"scene_number": 1, "narration": CITATION_CLAIM}]}
    verdict = ClaimVerdict(
        claim_id="C1", status="Supported", reason="Controlled verdict fixture",
        citation_assessments=[
            CitationAssessment(source_id="src-unknown", supports_claim=True, evidence_excerpt=CITATION_EVIDENCE)
        ],
    )
    result = _apply_verdicts(
        script,
        [ExtractedClaim(claim_id="C1", scene_number=1, exact_text=CITATION_CLAIM)],
        [verdict],
        _sources(CITATION_EVIDENCE),  # only src-1 exists; src-unknown is unknown
    )
    assert result.claims[0]["status"] == "Needs More Evidence"
    assert any("unknown citation" in issue for issue in result.citation_issues)
