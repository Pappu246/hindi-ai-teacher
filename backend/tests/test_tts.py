"""Unit tests for formula conversion, pronunciation and Sarvam audio storage."""

import base64
import struct
import uuid

import httpx
import pytest

from app.core.config import Settings
from app.services.tts import (
    SarvamTTSService,
    apply_pronunciation_dictionary,
    formula_to_speech,
    prepare_speech_text,
    split_text,
)


def wav_bytes() -> bytes:
    pcm = b"\x00\x00" * 8
    data = b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 22050, 44100, 2, 16)
    data += b"data" + struct.pack("<I", len(pcm)) + pcm
    return b"RIFF" + struct.pack("<I", len(data)) + data


def test_formula_to_speech_converts_common_symbols():
    spoken = formula_to_speech("E = mc^2")
    assert "equals" in spoken
    assert "squared" in spoken


def test_prepare_speech_text_expands_only_tagged_formulas():
    value = prepare_speech_text("Formula: <formula>a^2 + b^2 = c^2</formula>")
    assert "squared" in value
    assert "plus" in value
    assert "<formula>" not in value


def test_pronunciation_dictionary_replaces_whole_terms_case_insensitively():
    result = apply_pronunciation_dictionary("API and apiary", {"API": "ए पी आई"})
    assert result == "ए पी आई and apiary"


def test_custom_pronunciation_overrides_default():
    assert "ए पी आई" not in apply_pronunciation_dictionary("API", {"API": "ऐ पी आई"})


def test_split_text_respects_provider_limit_and_keeps_all_words():
    source = ("नमस्ते world! " * 300).strip()
    chunks = split_text(source)
    assert len(chunks) > 1
    assert all(len(chunk) <= 2500 for chunk in chunks)
    assert " ".join(chunks).replace("  ", " ") == source


@pytest.fixture
def settings():
    return Settings(
        sarvam_api_key="test-key",
        sarvam_model="bulbul:v4-flash",
        sarvam_speaker="shubh_enhi_ads",
        sarvam_language_code="hi-IN",
        sarvam_audio_codec="wav",
        supabase_url="https://project.supabase.co",
        supabase_service_role_key="service-test-key",
        supabase_storage_bucket="generated-media",
    )


@pytest.mark.asyncio
async def test_synthesize_script_calls_sarvam_and_uploads_private_storage(settings):
    wav = wav_bytes()
    requests = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.host == "api.sarvam.ai":
            assert request.headers["api-subscription-key"] == "test-key"
            assert b"language_code" in request.read()
            return httpx.Response(200, json={
                "request_id": "req-test",
                "audios": [base64.b64encode(wav).decode("ascii")],
            })
        assert request.url.path.startswith("/storage/v1/object/generated-media/")
        assert request.headers["authorization"] == "Bearer service-test-key"
        assert request.headers["x-upsert"] == "true"
        assert request.content == wav
        return httpx.Response(200, json={"Key": "stored"})

    service = SarvamTTSService(settings, transport=httpx.MockTransport(handler))
    job_id = uuid.uuid4()
    assets = await service.synthesize_script(job_id, {"scenes": [{"narration": "नमस्ते! API क्या है?"}]})
    assert len(assets) == 1
    assert assets[0]["storage_path"].startswith(f"{job_id}/audio/scene-01-part-01-")
    assert assets[0]["storage_path"].endswith(".wav")
    assert assets[0]["byte_size"] == len(wav)
    assert len(requests) == 2


@pytest.mark.asyncio
async def test_synthesize_script_rejects_non_uuid_job_id(settings):
    service = SarvamTTSService(settings)
    with pytest.raises(ValueError, match="valid UUID"):
        await service.synthesize_script("not-a-uuid", {"scenes": [{"narration": "Hello"}]})


@pytest.mark.asyncio
async def test_sarvam_http_error_is_not_silently_ignored(settings):
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": "rate limited"})

    service = SarvamTTSService(settings, transport=httpx.MockTransport(handler))
    with pytest.raises(httpx.HTTPStatusError):
        await service.synthesize_script(uuid.uuid4(), {"scenes": [{"narration": "नमस्ते"}]})


@pytest.mark.asyncio
async def test_missing_storage_credentials_fails_before_provider_call():
    settings = Settings(sarvam_api_key="test-key")
    service = SarvamTTSService(settings)
    with pytest.raises(RuntimeError, match="Supabase URL"):
        await service.synthesize_script(uuid.uuid4(), {"scenes": [{"narration": "नमस्ते"}]})
