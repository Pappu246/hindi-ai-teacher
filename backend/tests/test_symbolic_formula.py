"""Fail-closed symbolic/unit-formula guard regressions."""
from app.services.arithmetic import symbolic_formula_issue
from app.services.fact_checking import (
    ClaimVerdict,
    CitationAssessment,
    ExtractedClaim,
    _apply_verdicts,
)


def test_tagged_numeric_formula_not_flagged():
    assert symbolic_formula_issue("<formula>2 + 2 = 4</formula>") is None


def test_tagged_symbolic_formula_flagged():
    issue = symbolic_formula_issue("<formula>E = m * c^2</formula>")
    assert issue is not None
    assert "independent" in issue


def test_tagged_unit_formula_flagged():
    assert symbolic_formula_issue("<formula>v = 100 km / h</formula>") is not None


def test_tagged_non_equality_flagged():
    issue = symbolic_formula_issue("<formula>integral of f</formula>")
    assert issue is not None
    assert "equality" in issue


def test_untagged_prose_not_flagged():
    # Prose mentions of units/numbers are handled by the quantity guard, not this one.
    assert symbolic_formula_issue("Distance is 100 km in total.") is None


def test_untagged_symbolic_not_flagged():
    assert symbolic_formula_issue("F = m * a") is None


def _run(claim_text: str):
    sources = {
        "src": {
            "source_id": "src",
            "title": "Fixture",
            "url": "https://example.edu",
            "publisher": "Fixture",
            "evidence": claim_text,
        }
    }
    verdict = ClaimVerdict(
        claim_id="c1",
        status="Supported",
        reason="Controlled wrong verdict",
        citation_assessments=[
            CitationAssessment(source_id="src", supports_claim=True, evidence_excerpt=claim_text)
        ],
    )
    return _apply_verdicts(
        {"scenes": [{"scene_number": 1, "narration": claim_text}]},
        [ExtractedClaim(claim_id="c1", scene_number=1, exact_text=claim_text)],
        [verdict],
        sources,
    )


def test_apply_verdicts_downgrades_unverifiable_symbolic_formula():
    result = _run("<formula>E = m * c^2</formula>")
    assert result.claims[0]["status"] == "Needs More Evidence"
    assert "independent" in result.claims[0]["reason"]
    assert result.script["scenes"] == []
    assert result.status == "needs_review"


def test_apply_verdicts_keeps_verifiable_numeric_formula():
    result = _run("<formula>2 + 2 = 4</formula>")
    assert result.claims[0]["status"] == "Supported"
    assert result.status == "passed"
