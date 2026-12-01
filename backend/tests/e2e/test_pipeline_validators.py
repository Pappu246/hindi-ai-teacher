from __future__ import annotations

from tests.e2e.validators import (
    validate_audio_assets,
    validate_fact_check_result,
    validate_script_contract,
)


def test_fact_check_validator_rejects_unverified_claim_leakage() -> None:
    result = {
        "status": "passed_with_removals",
        "citation_accuracy": True,
        "script": {
            "scenes": [{"scene_number": 1, "narration": "Water evaporates.", "citation_ids": ["src-1"]}],
            "citations": [{"source_id": "src-1"}],
        },
        "claims": [
            {"claim_id": "C1", "status": "Unsupported", "claim_text": "Water evaporates.", "citation_ids": []}
        ],
    }
    errors = validate_fact_check_result(result, evidence_source_ids={"src-1"})
    assert any("unverified_claim_leaked_into_script" in error for error in errors)


def test_fact_check_validator_accepts_removed_unsupported_claim() -> None:
    result = {
        "status": "passed_with_removals",
        "citation_accuracy": True,
        "script": {
            "scenes": [{"scene_number": 1, "narration": "Verified statement.", "citation_ids": ["src-1"]}],
            "citations": [{"source_id": "src-1"}],
        },
        "claims": [
            {"claim_id": "C1", "status": "Supported", "claim_text": "Verified statement.", "citation_ids": ["src-1"]},
            {"claim_id": "C2", "status": "Unsupported", "claim_text": "Invented statement.", "citation_ids": []},
        ],
    }
    assert validate_fact_check_result(result, evidence_source_ids={"src-1"}) == []


def test_audio_validator_requires_every_scene_and_job_scoped_paths() -> None:
    job_id = "d2719f45-5b2a-4c9c-a31d-1dd5b86f9b10"
    assets = [
        {"scene_number": 1, "part_number": 1, "storage_path": f"{job_id}/audio/scene-01-part-01.wav", "byte_size": 2048},
        {"scene_number": 2, "part_number": 1, "storage_path": "other-job/audio/scene-02.wav", "byte_size": 2048},
    ]
    errors = validate_audio_assets(assets, job_id=job_id, scene_numbers={1, 2, 3})
    assert any("audio_scene_coverage_mismatch" in error for error in errors)
    assert any("audio_storage_path_outside_job_scope" in error for error in errors)


def test_audio_validator_rejects_empty_and_duplicate_chunks() -> None:
    job_id = "d2719f45-5b2a-4c9c-a31d-1dd5b86f9b10"
    asset = {"scene_number": 1, "part_number": 1, "storage_path": f"{job_id}/audio/a.wav", "byte_size": 0}
    errors = validate_audio_assets([asset, asset], job_id=job_id, scene_numbers={1})
    assert any("invalid_or_duplicate_audio_segment" in error for error in errors)
    assert any("empty_audio_asset" in error for error in errors)


def test_script_validator_rejects_wrong_topic_level_and_missing_concepts() -> None:
    from tests.e2e.test_topic_matrix import TOPICS, _script_for_case
    case = TOPICS[0]
    script = _script_for_case(case)
    errors = validate_script_contract(
        script,
        topic="Different topic",
        education_level="graduation",
        evidence_source_ids={"src-test"},
        required_concept_groups=[["not-present-concept"]],
    )
    assert any("topic_mismatch" in error for error in errors)
    assert any("education_level_mismatch" in error for error in errors)
    assert any("concept_coverage" in error for error in errors)
