"""Offline acceptance-contract tests for all ten MVP topics.

These tests validate the product contract and topic matrix. They do not call
paid providers and are not a substitute for running a real generation job.
Run from backend/: pytest tests/e2e -q
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.services.content import GeneratedScript, get_language_policy
from app.services.research import build_search_queries
from tests.e2e.validators import validate_script_contract

MATRIX_PATH = Path(__file__).with_name("topic_matrix.json")
TOPICS = json.loads(MATRIX_PATH.read_text(encoding="utf-8"))


def _script_for_case(case: dict) -> dict:
    concepts = [aliases[0] for aliases in case["required_concept_groups"]]
    scene_texts = [concepts[index:index + 2] for index in range(0, len(concepts), 2)]
    scenes = []
    for index, terms in enumerate(scene_texts, start=1):
        narration = (
            f"{case['topic']} में {', '.join(terms)} महत्वपूर्ण concepts हैं। "
            "इन्हें उदाहरण के साथ समझना और सही तरीके से लागू करना जरूरी है।"
        )
        per_scene_duration = max(1, len(narration) // 8)
        scenes.append({
            "scene_number": index,
            "title": f"{case['topic']} - Part {index}",
            "narration": narration,
            "on_screen_text": terms or [case["topic"]],
            "visual_description": f"Simple educational diagram for {case['topic']}",
            "duration_seconds": per_scene_duration,
            "citation_ids": ["src-test"],
        })
    duration = sum(scene["duration_seconds"] for scene in scenes)
    return {
        "topic": case["topic"],
        "education_level": case["education_level"],
        "language_policy": get_language_policy(case["education_level"]).model_dump(),
        "estimated_duration_seconds": duration,
        "scenes": scenes,
        "citations": [{
            "source_id": "src-test", "title": "Fixture source",
            "url": "https://example.edu/test", "publisher": "Test fixture",
        }],
        "revision_questions": [
            {"question": f"Question {index} about {case['topic']}?", "answer": "Fixture answer",
             "explanation": "Fixture explanation for schema validation."}
            for index in range(1, 4)
        ],
    }


def test_matrix_contains_exactly_ten_unique_topics() -> None:
    names = [item["topic"] for item in TOPICS]
    assert len(names) == 10
    assert len(set(names)) == 10


@pytest.mark.parametrize("case", TOPICS, ids=[item["topic"] for item in TOPICS])
def test_topic_has_level_policy_and_three_research_angles(case: dict) -> None:
    policy = get_language_policy(case["education_level"])
    assert policy.explanation_language
    assert policy.technical_terms
    assert policy.notes_language
    queries = build_search_queries(case["topic"], case["education_level"])
    assert len(queries) == 3
    assert all(case["topic"] in query for query in queries)
    assert case["expected_visuals"]
    assert case["expected_outputs"]


@pytest.mark.parametrize("case", TOPICS, ids=[item["topic"] for item in TOPICS])
def test_topic_script_schema_and_keyword_diagnostics_not_semantic_proof(case: dict) -> None:
    script = _script_for_case(case)
    GeneratedScript.model_validate(script)
    errors = validate_script_contract(
        script,
        topic=case["topic"],
        education_level=case["education_level"],
        evidence_source_ids={"src-test"},
        required_concept_groups=case["required_concept_groups"],
    )
    assert errors == []


def test_topic_script_rejects_unknown_citation_id() -> None:
    case = TOPICS[0]
    script = _script_for_case(case)
    script["scenes"][0]["citation_ids"] = ["invented-source"]
    errors = validate_script_contract(
        script,
        topic=case["topic"],
        education_level=case["education_level"],
        evidence_source_ids={"src-test"},
        required_concept_groups=case["required_concept_groups"],
    )
    assert any("unknown_citation_ids" in error for error in errors)
