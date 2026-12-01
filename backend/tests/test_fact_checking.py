import json

import httpx
import pytest

from app.core.config import Settings
from app.services.fact_checking import FactCheckingService, _apply_verdicts
from app.services.fact_checking import ClaimExtraction, ClaimVerdict, ExtractedClaim, CitationAssessment


SCRIPT = {
    "topic": "Water cycle",
    "scenes": [{
        "scene_number": 1,
        "title": "Water cycle",
        "narration": "Water evaporates due to heat. Water vapour turns into solid iron after cooling. Water vapour later condenses.",
        "citation_ids": ["src-1"],
    }],
    "citations": [],
}
SOURCES = [{
    "source_id": "src-1",
    "title": "Water science",
    "url": "https://example.edu/water",
    "publisher": "Example University",
    "content": "Heat from the Sun causes liquid water to evaporate. Water vapour cools and condenses into droplets.",
}]


def test_claim_extraction_schema_requires_exact_claim_text() -> None:
    parsed = ClaimExtraction.model_validate({
        "claims": [{"claim_id": "C1", "scene_number": 1, "exact_text": "Water evaporates due to heat."}]
    })
    assert parsed.claims[0].exact_text.endswith(".")


def test_supported_claim_requires_source_specific_supporting_excerpt() -> None:
    result = _apply_verdicts(
        SCRIPT,
        [
            ExtractedClaim(claim_id="C1", scene_number=1, exact_text="Water evaporates due to heat."),
            ExtractedClaim(claim_id="C2", scene_number=1, exact_text="Water vapour turns into solid iron after cooling."),
        ],
        [
            ClaimVerdict(
                claim_id="C1",
                status="Supported",
                reason="The source explicitly describes evaporation caused by solar heat.",
                citation_assessments=[CitationAssessment(
                    source_id="src-1",
                    supports_claim=True,
                    evidence_excerpt="Heat from the Sun causes liquid water to evaporate.",
                )],
            ),
            ClaimVerdict(
                claim_id="C2",
                status="Unsupported",
                reason="The supplied source says cooled water vapour condenses into droplets, not iron.",
                citation_assessments=[],
            ),
        ],
        {"src-1": {
            "source_id": "src-1", "title": "Water science", "url": "https://example.edu/water",
            "publisher": "Example University", "evidence": SOURCES[0]["content"],
        }},
    )
    assert result.status == "passed_with_removals"
    assert result.supported_claim_count == 1
    assert result.unsupported_claim_count == 1
    assert "solid iron" not in result.script["scenes"][0]["narration"]
    assert result.script["scenes"][0]["citation_ids"] == ["src-1"]


def test_needs_more_evidence_is_removed_from_publishable_script() -> None:
    result = _apply_verdicts(
        SCRIPT,
        [ExtractedClaim(claim_id="C1", scene_number=1, exact_text="Water vapour turns into solid iron after cooling.")],
        [ClaimVerdict(claim_id="C1", status="Needs More Evidence", reason="No relevant source passage.")],
        {"src-1": {
            "source_id": "src-1", "title": "Water science", "url": "https://example.edu/water",
            "publisher": "Example University", "evidence": SOURCES[0]["content"],
        }},
    )
    assert result.needs_more_evidence_count == 1
    assert "solid iron" not in result.script["scenes"][0]["narration"]


def test_unknown_citation_id_invalidates_citation_accuracy() -> None:
    result = _apply_verdicts(
        SCRIPT,
        [ExtractedClaim(claim_id="C1", scene_number=1, exact_text="Water evaporates due to heat.")],
        [ClaimVerdict(
            claim_id="C1",
            status="Supported",
            reason="Supported",
            citation_assessments=[CitationAssessment(
                source_id="made-up-id", supports_claim=True, evidence_excerpt="made up evidence"
            )],
        )],
        {"src-1": {
            "source_id": "src-1", "title": "Water science", "url": "https://example.edu/water",
            "publisher": "Example University", "evidence": SOURCES[0]["content"],
        }},
    )
    assert not result.citation_accuracy
    assert result.claims[0]["status"] == "Needs More Evidence"
    assert result.citation_issues


def test_missing_verdict_fails_closed_and_removes_claim() -> None:
    result = _apply_verdicts(
        SCRIPT,
        [ExtractedClaim(claim_id="C1", scene_number=1, exact_text="Water vapour turns into solid iron after cooling.")],
        [],
        {"src-1": {
            "source_id": "src-1", "title": "Water science", "url": "https://example.edu/water",
            "publisher": "Example University", "evidence": SOURCES[0]["content"],
        }},
    )
    assert result.needs_more_evidence_count == 1
    assert "solid iron" not in result.script["scenes"][0]["narration"]
    assert result.status == "needs_review"


def test_fabricated_citation_excerpt_downgrades_supported_claim() -> None:
    result = _apply_verdicts(
        SCRIPT,
        [ExtractedClaim(claim_id="C1", scene_number=1, exact_text="Water evaporates due to heat.")],
        [ClaimVerdict(
            claim_id="C1",
            status="Supported",
            reason="Claim appears supported.",
            citation_assessments=[CitationAssessment(
                source_id="src-1",
                supports_claim=True,
                evidence_excerpt="This fabricated quotation does not exist in the source.",
            )],
        )],
        {"src-1": {
            "source_id": "src-1", "title": "Water science", "url": "https://example.edu/water",
            "publisher": "Example University", "evidence": SOURCES[0]["content"],
        }},
    )
    assert result.claims[0]["status"] == "Needs More Evidence"
    assert not result.citation_accuracy
    assert "Water evaporates due to heat." not in result.script["scenes"][0]["narration"]


def test_claim_extraction_rejects_duplicate_ids() -> None:
    with pytest.raises(ValueError):
        ClaimExtraction.model_validate({"claims": [
            {"claim_id": "C1", "scene_number": 1, "exact_text": "First factual claim."},
            {"claim_id": "C1", "scene_number": 1, "exact_text": "Second factual claim."},
        ]})


def test_duplicate_verdicts_downgrade_claim_and_remove_it() -> None:
    source_map = {"src-1": {
        "source_id": "src-1", "title": "Water science", "url": "https://example.edu/water",
        "publisher": "Example University", "evidence": SOURCES[0]["content"],
    }}
    claim = ExtractedClaim(claim_id="C1", scene_number=1, exact_text="Water evaporates due to heat.")
    supported = ClaimVerdict(
        claim_id="C1",
        status="Supported",
        reason="Supported.",
        citation_assessments=[CitationAssessment(
            source_id="src-1", supports_claim=True,
            evidence_excerpt="Heat from the Sun causes liquid water to evaporate.",
        )],
    )
    conflicting = ClaimVerdict(
        claim_id="C1",
        status="Unsupported",
        reason="Conflicting duplicate verdict.",
    )
    result = _apply_verdicts(SCRIPT, [claim], [supported, conflicting], source_map)
    assert result.claims[0]["status"] == "Needs More Evidence"
    assert "Water evaporates due to heat." not in result.script["scenes"][0]["narration"]
    assert result.status == "needs_review"


@pytest.mark.asyncio
async def test_two_stage_extraction_and_verification_api_flow() -> None:
    replies = [
        {"claims": [
            {"claim_id": "C1", "scene_number": 1, "exact_text": "Water evaporates due to heat."},
            {"claim_id": "C2", "scene_number": 1, "exact_text": "Water vapour turns into solid iron after cooling."},
        ]},
        {"verdicts": [
            {"claim_id": "C1", "status": "Supported", "reason": "Explicitly supported.", "citation_assessments": [
                {"source_id": "src-1", "supports_claim": True, "evidence_excerpt": "Heat from the Sun causes liquid water to evaporate."}
            ]},
            {"claim_id": "C2", "status": "Unsupported", "reason": "The evidence describes condensation into water droplets, not iron.", "citation_assessments": []},
        ]},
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
    assert result["supported_claim_count"] == 1
    assert result["unsupported_claim_count"] == 1
    assert result["removed_claim_count"] == 1
    assert len(replies) == 0


@pytest.mark.asyncio
async def test_invalid_model_claim_alignment_fails_closed() -> None:
    replies = [
        {"claims": [{"claim_id": "C1", "scene_number": 1, "exact_text": "This is not in the script."}]}
    ]

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(replies.pop(0))}}]})

    service = FactCheckingService(
        Settings(openai_api_key="test-key"),
        extraction_prompt="extract",
        verification_prompt="verify",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(RuntimeError, match="failed closed"):
        await service.verify_script(SCRIPT, SOURCES)


@pytest.mark.asyncio
async def test_missing_api_key_blocks_fact_checking() -> None:
    service = FactCheckingService(Settings(openai_api_key=None))
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        await service.verify_script(SCRIPT, SOURCES)
