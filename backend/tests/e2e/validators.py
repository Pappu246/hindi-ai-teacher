"""Acceptance validators for exported Hindi AI Teacher generation runs.

These checks validate artifacts produced by a real pipeline run. They do not
pretend mocked fixtures are proof of factual correctness or provider uptime.
"""
from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Mapping, Sequence

from pydantic import ValidationError

from app.services.content import GeneratedScript


def validate_script_contract(
    script: Mapping[str, Any],
    *,
    topic: str,
    education_level: str,
    evidence_source_ids: set[str],
    required_concept_groups: Sequence[Sequence[str]] = (),
) -> list[str]:
    # Schema/citation/keyword diagnostics only; success is NOT semantic coverage proof.
    # The integrated CoverageService must validate teaching spans/objectives separately.
    errors: list[str] = []
    try:
        parsed = GeneratedScript.model_validate(script)
    except ValidationError as exc:
        return [f"script_schema: {exc}"]
    if parsed.topic != topic:
        errors.append(f"topic_mismatch: expected {topic!r}, got {parsed.topic!r}")
    if parsed.education_level != education_level:
        errors.append(f"education_level_mismatch: expected {education_level!r}, got {parsed.education_level!r}")
    used_ids = {source_id for scene in parsed.scenes for source_id in scene.citation_ids}
    unknown = sorted(used_ids - evidence_source_ids)
    if unknown:
        errors.append(f"unknown_citation_ids: {unknown}")
    if not used_ids:
        errors.append("missing_scene_citations")
    searchable = " ".join(
        scene.title + " " + scene.narration + " " + " ".join(scene.on_screen_text)
        for scene in parsed.scenes
    ).casefold()
    for index, aliases in enumerate(required_concept_groups, start=1):
        if aliases and not any(alias.casefold() in searchable for alias in aliases):
            errors.append(f"concept_coverage: missing concept group {index}: {list(aliases)}")
    return errors


def validate_fact_check_result(
    result: Mapping[str, Any],
    *,
    evidence_source_ids: set[str],
) -> list[str]:
    errors: list[str] = []
    if result.get("status") not in {"passed", "passed_with_removals"}:
        errors.append(f"fact_check_status: {result.get('status')!r}")
    if result.get("citation_accuracy") is not True:
        errors.append("citation_accuracy_not_true")
    script = result.get("script")
    if not isinstance(script, Mapping) or not isinstance(script.get("scenes"), list) or not script["scenes"]:
        errors.append("fact_check_missing_publishable_scenes")
        return errors
    publishable_text = " ".join(str(scene.get("narration") or "") for scene in script["scenes"])
    for claim in result.get("claims", []):
        if not isinstance(claim, Mapping):
            errors.append("malformed_claim_report")
            continue
        status = claim.get("status")
        exact_text = str(claim.get("claim_text") or "")
        if status == "Supported":
            ids = set(claim.get("citation_ids") or [])
            if not ids or not ids.issubset(evidence_source_ids):
                errors.append(f"supported_claim_missing_valid_citation: {claim.get('claim_id')}")
        elif status in {"Unsupported", "Needs More Evidence"}:
            if exact_text and exact_text in publishable_text:
                errors.append(f"unverified_claim_leaked_into_script: {claim.get('claim_id')}")
        else:
            errors.append(f"unknown_claim_status: {status!r}")
    declared_ids = {
        str(item.get("source_id"))
        for item in script.get("citations", [])
        if isinstance(item, Mapping) and item.get("source_id")
    }
    for scene in script["scenes"]:
        if not set(scene.get("citation_ids") or []).issubset(declared_ids):
            errors.append(f"publishable_scene_uses_undeclared_citation: {scene.get('scene_number')}")
    return errors


def validate_audio_assets(
    audio_assets: Sequence[Mapping[str, Any]],
    *,
    job_id: str,
    scene_numbers: set[int],
) -> list[str]:
    errors: list[str] = []
    seen: set[tuple[int, int]] = set()
    covered: set[int] = set()
    prefix = f"{job_id}/audio/"
    for asset in audio_assets:
        try:
            scene_number = int(asset["scene_number"])
            part_number = int(asset["part_number"])
            path = str(asset["storage_path"])
            byte_size = int(asset["byte_size"])
        except (KeyError, TypeError, ValueError):
            errors.append("malformed_audio_asset_metadata")
            continue
        key = (scene_number, part_number)
        if scene_number < 1 or part_number < 1 or key in seen:
            errors.append(f"invalid_or_duplicate_audio_segment: {key}")
        seen.add(key)
        covered.add(scene_number)
        if not path.startswith(prefix) or ".." in Path(path).parts:
            errors.append(f"audio_storage_path_outside_job_scope: {path}")
        if Path(path).suffix.lower() not in {".wav", ".mp3", ".ogg", ".flac"}:
            errors.append(f"unsupported_audio_extension: {path}")
        if byte_size <= 0:
            errors.append(f"empty_audio_asset: {path}")
    if covered != scene_numbers:
        errors.append(f"audio_scene_coverage_mismatch: expected {sorted(scene_numbers)}, got {sorted(covered)}")
    for scene_number in scene_numbers:
        parts = sorted(part for scene, part in seen if scene == scene_number)
        if parts and parts != list(range(1, len(parts) + 1)):
            errors.append(f"non_contiguous_audio_parts: scene {scene_number}")
    return errors


def _validate_srt(path: Path) -> list[str]:
    errors: list[str] = []
    try:
        content = path.read_text(encoding="utf-8-sig")
    except OSError as exc:
        return [f"subtitle_unreadable: {exc}"]
    if not content.strip():
        return ["subtitle_empty"]
    blocks = re.split(r"\n\s*\n", content.strip())
    timestamp = re.compile(r"^\d{2,}:\d{2}:\d{2},\d{3} --> \d{2,}:\d{2}:\d{2},\d{3}$")
    previous_end = -1

    def to_ms(value: str) -> int:
        hours, minutes, seconds = value.replace(",", ":").split(":")[:3]
        millis = value.rsplit(",", 1)[1]
        return int(hours)*3_600_000 + int(minutes)*60_000 + int(seconds)*1000 + int(millis)

    for index, block in enumerate(blocks, start=1):
        lines = block.splitlines()
        if len(lines) < 3 or lines[0].strip() != str(index) or not timestamp.match(lines[1].strip()):
            errors.append(f"invalid_srt_block: {index}")
            continue
        start, end = lines[1].split(" --> ")
        start_ms, end_ms = to_ms(start), to_ms(end)
        if start_ms < previous_end or end_ms <= start_ms:
            errors.append(f"invalid_srt_timing: {index}")
        previous_end = end_ms
        if not any(line.strip() for line in lines[2:]):
            errors.append(f"empty_srt_text: {index}")
    return errors


def validate_artifacts(artifacts: Mapping[str, Any]) -> list[str]:
    """Validate local MP4, Hindi SRT and notes PDF paths in a run manifest."""
    required = {"video_mp4", "subtitles_srt", "notes_pdf"}
    missing = sorted(required - set(artifacts))
    if missing:
        return [f"missing_artifact_fields: {missing}"]
    errors: list[str] = []
    paths: dict[str, Path] = {}
    for key in required:
        path = Path(str(artifacts[key]))
        if not path.is_file() or path.stat().st_size == 0:
            errors.append(f"artifact_missing_or_empty: {key}")
        else:
            paths[key] = path
    if "subtitles_srt" in paths:
        errors.extend(_validate_srt(paths["subtitles_srt"]))
    if "video_mp4" in paths:
        if paths["video_mp4"].suffix.lower() != ".mp4":
            errors.append("video_extension_not_mp4")
        ffprobe = shutil.which("ffprobe")
        if ffprobe:
            result = subprocess.run(
                [ffprobe, "-v", "error", "-show_entries", "format=duration",
                 "-show_entries", "stream=codec_type", "-of", "json", str(paths["video_mp4"])],
                capture_output=True, text=True, check=False, timeout=30,
            )
            if result.returncode != 0:
                errors.append("ffprobe_rejected_video")
            else:
                try:
                    metadata = json.loads(result.stdout)
                    duration = float(metadata["format"]["duration"])
                    stream_types = {item.get("codec_type") for item in metadata.get("streams", [])}
                    if not math.isfinite(duration) or duration <= 0:
                        errors.append(f"video_duration_not_positive: {duration:.2f}s")
                    if not {"video", "audio"}.issubset(stream_types):
                        errors.append(f"video_streams_missing: {sorted(stream_types)}")
                except (KeyError, TypeError, ValueError, json.JSONDecodeError):
                    errors.append("ffprobe_metadata_invalid")
        else:
            errors.append("ffprobe_unavailable_video_not_fully_verified")
    if "notes_pdf" in paths and paths["notes_pdf"].read_bytes()[:5] != b"%PDF-":
        errors.append("notes_file_is_not_a_pdf")
    return errors
