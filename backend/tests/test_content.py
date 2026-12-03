import json

import httpx
import pytest

from app.core.config import Settings
from app.services.content import (
    ContentGenerationService,
    GeneratedScript,
    _prepare_evidence,
    _validate_formula_tags,
    apply_language_mode,
    get_language_policy,
)


def valid_response() -> dict:
    return {
        "topic": "Photosynthesis",
        "education_level": "class_9_10",
        "language_policy": get_language_policy("class_9_10").model_dump(),
        "estimated_duration_seconds": 180,
        "scenes": [
            {
                "scene_number": index,
                "title": f"Scene {index}",
                "narration": "पौधे इस प्रक्रिया में प्रकाश ऊर्जा का उपयोग करके भोजन बनाते हैं।",
                "on_screen_text": ["Photosynthesis"],
                "visual_description": "पत्ती और सूर्य का simple diagram",
                "duration_seconds": 60,
                "citation_ids": ["src-ncert"],
            }
            for index in range(1, 4)
        ],
        "citations": [],
        "revision_questions": [
            {"question": f"Question {index}: photosynthesis क्या है?", "answer": "भोजन बनाने की प्रक्रिया", "explanation": "पौधे प्रकाश ऊर्जा का उपयोग करते हैं।"}
            for index in range(1, 4)
        ],
    }


EVIDENCE = [{
    "source_id": "src-ncert",
    "title": "NCERT Science",
    "url": "https://ncert.nic.in/science",
    "publisher": "NCERT",
    "content": "Green plants use light energy to synthesize food from carbon dioxide and water.",
}]


def test_language_policy_is_class_specific() -> None:
    assert get_language_policy("class_6_8").explanation_language == "Simple Hindi"
    assert "English" in get_language_policy("class_9_10").technical_terms
    assert get_language_policy("class_11_12").explanation_language == "Hindi"
    assert get_language_policy("graduation").explanation_language == "Hinglish"
    with pytest.raises(ValueError):
        get_language_policy("class_5")


def test_evidence_requires_stable_id_and_content() -> None:
    prepared, ids = _prepare_evidence(EVIDENCE)
    assert prepared[0]["source_id"] == "src-ncert"
    assert ids == {"src-ncert"}
    with pytest.raises(ValueError):
        _prepare_evidence([{"title": "Missing ID", "url": "https://example.org", "content": "Text"}])


def test_script_schema_requires_exactly_three_questions_and_valid_duration() -> None:
    payload = valid_response()
    assert GeneratedScript.model_validate(payload).estimated_duration_seconds == 180
    payload["revision_questions"].pop()
    with pytest.raises(ValueError):
        GeneratedScript.model_validate(payload)


def test_script_schema_rejects_non_sequential_scenes() -> None:
    payload = valid_response()
    payload["scenes"][1]["scene_number"] = 4
    with pytest.raises(ValueError):
        GeneratedScript.model_validate(payload)


def test_formula_tags_balanced_pass() -> None:
    script = GeneratedScript.model_validate(valid_response())
    script.scenes[0].narration = "श्रेणी का सूत्र <formula>a + b = c</formula> है।"
    assert _validate_formula_tags(script) is script


def test_formula_tags_unbalanced_rejected() -> None:
    script = GeneratedScript.model_validate(valid_response())
    script.scenes[0].narration = "श्रेणी का सूत्र <formula>a + b = c है।"
    with pytest.raises(ValueError, match="unbalanced"):
        _validate_formula_tags(script)


def test_formula_tags_empty_rejected() -> None:
    script = GeneratedScript.model_validate(valid_response())
    script.scenes[0].narration = "श्रेणी का सूत्र <formula></formula> है।"
    with pytest.raises(ValueError, match="empty"):
        _validate_formula_tags(script)


def test_apply_language_mode_hi_favours_pure_hindi() -> None:
    policy = apply_language_mode(get_language_policy("class_9_10"), "hi")
    assert policy.explanation_language == "Hindi"


def test_apply_language_mode_hinglish_favours_hinglish() -> None:
    policy = apply_language_mode(get_language_policy("class_6_8"), "hinglish")
    assert policy.explanation_language == "Hinglish"


def test_apply_language_mode_hi_en_keeps_level_default() -> None:
    base = get_language_policy("class_11_12")
    assert apply_language_mode(base, "hi-en") == base


def test_apply_language_mode_rejects_unknown() -> None:
    with pytest.raises(ValueError, match="Unsupported language mode"):
        apply_language_mode(get_language_policy("class_9_10"), "klingon")


def test_script_validates_with_matching_language_mode() -> None:
    payload = valid_response()
    payload["language_mode"] = "hi"
    payload["language_policy"] = apply_language_mode(
        get_language_policy("class_9_10"), "hi"
    ).model_dump()
    script = GeneratedScript.model_validate(payload)
    assert script.language_mode == "hi"


def test_script_rejects_policy_mismatched_to_language_mode() -> None:
    payload = valid_response()
    payload["language_mode"] = "hi"
    # base class_9_10 policy does not match the "hi" adjusted expectation
    with pytest.raises(ValueError, match="language mode"):
        GeneratedScript.model_validate(payload)


def test_script_schema_rejects_wrong_language_policy() -> None:
    payload = valid_response()
    payload["language_policy"] = get_language_policy("graduation").model_dump()
    with pytest.raises(ValueError):
        GeneratedScript.model_validate(payload)


@pytest.mark.asyncio
async def test_generation_returns_only_grounded_citations() -> None:
    response_payload = {
        "choices": [{"message": {"content": json.dumps(valid_response(), ensure_ascii=False)}}]
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/chat/completions"
        body = json.loads(request.content)
        assert body["response_format"] == {"type": "json_object"}
        assert "src-ncert" in body["messages"][1]["content"]
        return httpx.Response(200, json=response_payload)

    service = ContentGenerationService(
        Settings(openai_api_key="test-key", openai_base_url="https://api.openai.com/v1"),
        prompt="test prompt",
        transport=httpx.MockTransport(handler),
    )
    result = await service.generate_script("Photosynthesis", "class_9_10", EVIDENCE)
    assert len(result["scenes"]) == 3
    assert len(result["revision_questions"]) == 3
    assert result["citations"] == [{
        "source_id": "src-ncert",
        "title": "NCERT Science",
        "url": "https://ncert.nic.in/science",
        "publisher": "NCERT",
    }]


@pytest.mark.asyncio
async def test_generation_rejects_model_invented_citation_ids() -> None:
    payload = valid_response()
    payload["scenes"][0]["citation_ids"] = ["invented-source"]
    response_payload = {"choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}]}

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=response_payload)

    service = ContentGenerationService(
        Settings(openai_api_key="test-key"),
        prompt="test prompt",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ValueError, match="unknown citation IDs"):
        await service.generate_script("Photosynthesis", "class_9_10", EVIDENCE)


@pytest.mark.asyncio
async def test_generation_fails_without_api_key() -> None:
    service = ContentGenerationService(Settings(openai_api_key=None), prompt="test prompt")
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        await service.generate_script("Photosynthesis", "class_9_10", EVIDENCE)
