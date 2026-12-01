from app.services.video import _safe_storage_path, build_subtitle_cues, cues_to_srt


def test_safe_storage_path_accepts_job_scoped_audio():
    job_id = "d2719f45-5b2a-4c9c-a31d-1dd5b86f9b10"
    value = f"{job_id}/audio/scene-01-part-01.wav"
    assert _safe_storage_path(job_id, value, kind="audio") == value


def test_safe_storage_path_rejects_traversal_and_other_jobs():
    import pytest
    job_id = "d2719f45-5b2a-4c9c-a31d-1dd5b86f9b10"
    with pytest.raises(ValueError):
        _safe_storage_path(job_id, f"{job_id}/audio/../private.wav", kind="audio")
    with pytest.raises(ValueError):
        _safe_storage_path(job_id, "other-job/audio/scene.wav", kind="audio")


def test_subtitle_cues_are_ordered_and_cover_each_scene_duration():
    scenes = [
        {"narration": "पहला वाक्य। दूसरा वाक्य!"},
        {"narration": "तीसरा वाक्य।"},
    ]
    cues = build_subtitle_cues(scenes, [4.0, 2.0])
    assert len(cues) == 3
    assert cues[0]["start_seconds"] == 0
    assert cues[-1]["end_seconds"] == 6
    assert cues[0]["end_frame"] <= cues[1]["start_frame"] + 1


def test_srt_export_uses_hindi_text_and_srt_timestamps():
    cues = build_subtitle_cues([{"narration": "नमस्ते दुनिया।"}], [2.0])
    srt = cues_to_srt(cues)
    assert "नमस्ते दुनिया।" in srt
    assert "00:00:00,000 --> 00:00:02,000" in srt
