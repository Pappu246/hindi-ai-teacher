"""Bounded claim-vs-excerpt numeric agreement regressions."""

from app.services.fact_checking import (
    ClaimVerdict,
    CitationAssessment,
    ExtractedClaim,
    _apply_verdicts,
)
from app.services.numeric_entailment import numeric_claim_disagreement


_SCRIPT = {"scenes": [{"scene_number": 1, "narration": "पृथ्वी का औसत तापमान 25 डिग्री सेल्सियस है।"}]}


def _run_supported_with_excerpt(excerpt: str):
    """The excerpt is also the source evidence so only the numeric guard can fire."""
    sources = {
        "src-1": {
            "source_id": "src-1",
            "title": "Climate reference",
            "url": "https://example.com/climate",
            "publisher": "Reputable",
            "evidence": excerpt,
        }
    }
    verdict = ClaimVerdict(
        claim_id="C1",
        status="Supported",
        reason="Source states the temperature.",
        citation_assessments=[
            CitationAssessment(source_id="src-1", supports_claim=True, evidence_excerpt=excerpt)
        ],
    )
    return _apply_verdicts(
        _SCRIPT,
        [ExtractedClaim(claim_id="C1", scene_number=1, exact_text="पृथ्वी का औसत तापमान 25 डिग्री सेल्सियस है।")],
        [verdict],
        sources,
    )


def test_apply_verdicts_downgrades_numeric_value_without_excerpt_backing() -> None:
    result = _run_supported_with_excerpt("पृथ्वी का औसत तापमान 30 डिग्री सेल्सियस रहता है।")
    assert result.claims[0]["status"] == "Needs More Evidence"
    assert "25" in result.claims[0]["reason"]
    assert result.script["scenes"] == []
    assert result.status == "needs_review"


def test_apply_verdicts_keeps_supported_when_value_is_in_excerpt() -> None:
    result = _run_supported_with_excerpt("पृथ्वी का औसत तापमान 25 डिग्री सेल्सियस रहता है।")
    assert result.claims[0]["status"] == "Supported"
    retained = result.script["scenes"]
    assert len(retained) == 1
    assert retained[0]["narration"] == "पृथ्वी का औसत तापमान 25 डिग्री सेल्सियस है।"
    assert retained[0]["citation_ids"] == ["src-1"]
    assert result.status == "passed"





def test_value_present_in_excerpt_passes() -> None:
    claim = "पृथ्वी का औसत तापमान 25 डिग्री सेल्सियस है।"
    excerpt = "पृथ्वी का औसत तापमान 25 डिग्री सेल्सियस रहता है।"
    assert numeric_claim_disagreement(claim, [excerpt]) is None


def test_value_absent_from_excerpts_flagged() -> None:
    claim = "पृथ्वी का औसत तापमान 25 डिग्री सेल्सियस है।"
    excerpt = "पृथ्वी का औसत तापमान 30 डिग्री सेल्सियस रहता है।"
    issue = numeric_claim_disagreement(claim, [excerpt])
    assert issue is not None
    assert "25" in issue


def test_value_present_in_any_excerpt_passes() -> None:
    claim = "ग्राह कीsiden्तिक दूरी 149.6 मिलियन किलोमीटर है।"
    excerpts = ["ग्रहों की दूरी varies", "पृथ्वी-सूरज दूरी 149.6 मिलियन km"]
    assert numeric_claim_disagreement(claim, excerpts) is None


def test_unit_less_number_not_checked() -> None:
    # Equations/derivations are left to the arithmetic guard, not this one.
    claim = "energy equals mass times c squared"
    assert numeric_claim_disagreement(claim, ["unrelated text"]) is None


def test_devanagari_digits_normalized() -> None:
    claim = "वार्षिक rainfall ३०० मिमी है।"
    excerpt = "annual rainfall is 300 mm."
    assert numeric_claim_disagreement(claim, [excerpt]) is None


def test_budget_overrun_fails_closed() -> None:
    claim = "value " + "1 mm " * 2000
    issue = numeric_claim_disagreement(claim, ["anything"])
    assert issue is not None
    assert "budget" in issue


def test_no_quantity_returns_none() -> None:
    assert numeric_claim_disagreement("यह एक सामान्य वाक्य है।", ["anything"]) is None


def test_partial_number_not_matched() -> None:
    # Claim value 25 must not be satisfied by 250 in the excerpt.
    claim = "तापमान 25 डिग्री है।"
    excerpt = "तापमान 250 डिग्री है।"
    issue = numeric_claim_disagreement(claim, [excerpt])
    assert issue is not None
