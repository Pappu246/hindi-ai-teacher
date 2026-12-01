from __future__ import annotations

from pathlib import Path

from tests.e2e.validators import _validate_srt, validate_artifacts


def test_srt_validator_accepts_ordered_hindi_cues(tmp_path: Path) -> None:
    path = tmp_path / "subtitles.hi.srt"
    path.write_text(
        "1\n00:00:00,000 --> 00:00:02,000\nनमस्ते दुनिया।\n\n"
        "2\n00:00:02,000 --> 00:00:04,000\nअगला वाक्य।\n",
        encoding="utf-8",
    )
    assert _validate_srt(path) == []


def test_srt_validator_rejects_overlapping_or_invalid_cues(tmp_path: Path) -> None:
    path = tmp_path / "broken.srt"
    path.write_text(
        "1\n00:00:00,000 --> 00:00:03,000\nपहला।\n\n"
        "2\n00:00:02,000 --> 00:00:01,000\nदूसरा।\n",
        encoding="utf-8",
    )
    errors = _validate_srt(path)
    assert any("invalid_srt_timing" in error for error in errors)


def test_artifact_validator_requires_mp4_srt_and_pdf() -> None:
    errors = validate_artifacts({"video_mp4": "missing.mp4"})
    assert errors == ["missing_artifact_fields: ['notes_pdf', 'subtitles_srt']"]


def test_artifact_validator_checks_pdf_signature_and_srt_file(tmp_path: Path, monkeypatch) -> None:
    import tests.e2e.validators as validators

    video = tmp_path / "video.mp4"
    video.write_bytes(b"not-a-real-video")
    subtitles = tmp_path / "subtitles.srt"
    subtitles.write_text("1\n00:00:00,000 --> 00:00:02,000\nहिंदी उपशीर्षक।\n", encoding="utf-8")
    pdf = tmp_path / "notes.pdf"
    pdf.write_bytes(b"NOT-PDF")
    monkeypatch.setattr(validators.shutil, "which", lambda _: None)

    errors = validate_artifacts({
        "video_mp4": str(video),
        "subtitles_srt": str(subtitles),
        "notes_pdf": str(pdf),
    })
    assert "notes_file_is_not_a_pdf" in errors
    assert "ffprobe_unavailable_video_not_fully_verified" in errors


def test_srt_validator_supports_more_than_two_digit_hours(tmp_path):
    path = tmp_path / 'long.srt'
    path.write_text('1\n100:00:00,000 --> 100:00:02,000\nहिंदी पाठ।\n', encoding='utf-8')
    assert _validate_srt(path)==[]
