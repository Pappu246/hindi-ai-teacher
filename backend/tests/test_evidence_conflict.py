"""Adversarial regression tests for R05: contradictory evidence detection.

A claim backed by mutually contradictory supporting excerpts, or by a source
explicitly recorded as not supporting the claim, must never stay Supported.
Contextual qualifiers must not be treated as contradictions.
"""
import json

import httpx
import pytest

from app.core.config import Settings
from app.services.evidence_conflict import cross_source_conflict, excerpt_conflict_issue
from app.services.fact_checking import FactCheckingService, _apply_verdicts
from app.services.fact_checking import ClaimVerdict, CitationAssessment, ExtractedClaim

SCRIPT = {
    "topic": "पृथ्वी की परिक्रमा",
    "scenes": [{
        "scene_number": 1,
        "title": "पृथ्वी की परिक्रमा",
        "narration": "पृथ्वी सूर्य का चक्कर पूरा करने में 365 दिन लेती है।",
        "citation_ids": [],
    }],
    "citations": [],
}
SOURCES = [
    {
        "source_id": "src-1",
        "title": "सौरमंडल",
        "url": "https://example.edu/orbit",
        "publisher": "Example University",
        "content": "पृथ्वी सूर्य का चक्कर पूरा करने में 365 दिन लेती है।",
    },
    {
        "source_id": "src-2",
        "title": "परिक्रमा गणित",
        "url": "https://example.edu/orbit-math",
        "publisher": "Example Institute",
        "content": "लीप वर्ष में पृथ्वी सूर्य की परिक्रमा 366 दिन में पूरी होती है।",
    },
]


def _source_map() -> dict[str, dict[str, str]]:
    return {
        source["source_id"]: {
            "source_id": source["source_id"],
            "title": source["title"],
            "url": source["url"],
            "publisher": source["publisher"],
            "evidence": source["content"],
        }
        for source in SOURCES
    }


def _supported_verdict(*assessments: CitationAssessment) -> ClaimVerdict:
    return ClaimVerdict(
        claim_id="C1",
        status="Supported",
        reason="Sources directly state the orbital period.",
        citation_assessments=list(assessments),
    )


def _run(verdict: ClaimVerdict):
    return _apply_verdicts(
        SCRIPT,
        [ExtractedClaim(claim_id="C1", scene_number=1, exact_text="पृथ्वी सूर्य का चक्कर पूरा करने में 365 दिन लेती है।")],
        [verdict],
        _source_map(),
    )


def test_contradicting_supporting_excerpts_block_supported_verdict() -> None:
    verdict = _supported_verdict(
        CitationAssessment(source_id="src-1", supports_claim=True, evidence_excerpt="पृथ्वी सूर्य का चक्कर पूरा करने में 365 दिन लेती है।"),
        CitationAssessment(source_id="src-2", supports_claim=True, evidence_excerpt="पृथ्वी सूर्य की परिक्रमा 366 दिन में पूरी होती है।"),
    )
    result = _run(verdict)
    assert result.claims[0]["status"] == "Needs More Evidence"
    assert "src-1" in result.claims[0]["reason"] and "src-2" in result.claims[0]["reason"]
    assert result.claims[0]["citation_ids"] == []
    assert result.claims[0]["citation_assessments"], "provenance must be preserved in the report"
    assert result.script["scenes"] == []
    assert result.status == "needs_review"
    assert not result.citation_accuracy


def test_contextual_qualifiers_are_not_treated_as_contradictions() -> None:
    verdict = _supported_verdict(
        CitationAssessment(source_id="src-1", supports_claim=True, evidence_excerpt="पृथ्वी सूर्य का चक्कर पूरा करने में 365 दिन लेती है।"),
        CitationAssessment(source_id="src-2", supports_claim=True, evidence_excerpt="लीप वर्ष में पृथ्वी सूर्य की परिक्रमा 366 दिन में पूरी होती है।"),
    )
    result = _run(verdict)
    assert result.claims[0]["status"] == "Supported"
    assert sorted(result.claims[0]["citation_ids"]) == ["src-1", "src-2"]
    assert result.status == "passed"


def test_disputed_source_assessment_blocks_supported_verdict() -> None:
    verdict = _supported_verdict(
        CitationAssessment(source_id="src-1", supports_claim=True, evidence_excerpt="पृथ्वी सूर्य का चक्कर पूरा करने में 365 दिन लेती है।"),
        CitationAssessment(source_id="src-2", supports_claim=False, evidence_excerpt="पृथ्वी सूर्य की परिक्रमा 366 दिन में पूरी होती है।"),
    )
    result = _run(verdict)
    assert result.claims[0]["status"] == "Needs More Evidence"
    assert "src-2" in result.claims[0]["reason"]
    assert result.claims[0]["citation_ids"] == []
    assert result.claims[0]["citation_assessments"], "provenance must be preserved in the report"
    assert result.status == "needs_review"


def test_bare_not_supporting_flag_without_excerpt_is_not_a_dispute() -> None:
    verdict = _supported_verdict(
        CitationAssessment(source_id="src-1", supports_claim=True, evidence_excerpt="पृथ्वी सूर्य का चक्कर पूरा करने में 365 दिन लेती है।"),
        CitationAssessment(source_id="src-2", supports_claim=False, evidence_excerpt=""),
    )
    result = _run(verdict)
    assert result.claims[0]["status"] == "Supported"


def test_single_source_claims_are_unaffected() -> None:
    verdict = _supported_verdict(
        CitationAssessment(source_id="src-1", supports_claim=True, evidence_excerpt="पृथ्वी सूर्य का चक्कर पूरा करने में 365 दिन लेती है।"),
    )
    result = _run(verdict)
    assert result.claims[0]["status"] == "Supported"
    assert result.status == "passed"


def test_conflict_detector_detects_same_unit_different_values() -> None:
    assert excerpt_conflict_issue("365 दिन", "366 दिन") is not None
    assert excerpt_conflict_issue("३६५ दिन", "366 दिन") is not None
    assert excerpt_conflict_issue("45% कार्बन", "46% कार्बन") is not None
    assert excerpt_conflict_issue("about 45% students", "46% students") is None
    assert excerpt_conflict_issue("लगभग 365 दिन", "366 दिन") is None
    assert excerpt_conflict_issue("सन् 1950 में 2.5 अरब", "सन् 2020 में 7.8 अरब") is None
    assert excerpt_conflict_issue("365.24 दिन", "365.25 दिन") is not None
    assert excerpt_conflict_issue("1,400 मीटर", "1400 मीटर") is None
    assert excerpt_conflict_issue("365 दिन", "365 घंटे") is None
    assert excerpt_conflict_issue("365 दिन", "365 दिन") is None
    assert cross_source_conflict(["365 दिन", "366 दिन", "367 दिन"]) is not None
    assert cross_source_conflict(["365 दिन"]) is None


def test_conflict_detector_fails_closed_on_budget_overrun() -> None:
    excerpt = " ".join(f"{value} मीटर" for value in range(40))
    issue = excerpt_conflict_issue(excerpt, "365 दिन")
    assert issue is not None and "budget" in issue


@pytest.mark.asyncio
async def test_verifier_claiming_supported_despite_conflicting_sources_is_overridden() -> None:
    """Adversarial: the verifier LLM asserts Supported on contradictory evidence."""
    replies = [
        {"claims": [
            {"claim_id": "C1", "scene_number": 1, "exact_text": "पृथ्वी सूर्य का चक्कर पूरा करने में 365 दिन लेती है।"}
        ]},
        {"verdicts": [{
            "claim_id": "C1",
            "status": "Supported",
            "reason": "Both sources state an orbital period.",
            "citation_assessments": [
                {"source_id": "src-1", "supports_claim": True, "evidence_excerpt": "पृथ्वी सूर्य का चक्कर पूरा करने में 365 दिन लेती है।"},
                {"source_id": "src-2", "supports_claim": True, "evidence_excerpt": "पृथ्वी सूर्य की परिक्रमा 366 दिन में पूरी होती है।"},
            ],
        }]},
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["response_format"] == {"type": "json_object"}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(replies.pop(0))}}]})

    service = FactCheckingService(
        Settings(openai_api_key="test-key"),
        extraction_prompt="extract",
        verification_prompt="verify",
        transport=httpx.MockTransport(handler),
    )
    result = await service.verify_script(SCRIPT, SOURCES)
    assert result["supported_claim_count"] == 0
    assert result["claims"][0]["status"] == "Needs More Evidence"
    assert result["claims"][0]["citation_ids"] == []
    assert result["script"]["scenes"] == []
    assert result["status"] == "needs_review"
