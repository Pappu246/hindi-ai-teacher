"""Sarvam-backed Hindi/Hinglish speech synthesis and private audio storage."""

from __future__ import annotations

import base64
import binascii
import logging
import re
from dataclasses import dataclass
from typing import Any, Mapping
from uuid import UUID

import httpx

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)
SARVAM_TTS_URL = "https://api.sarvam.ai/text-to-speech"
MAX_TEXT_CHARS = 2500

DEFAULT_PRONUNCIATIONS: dict[str, str] = {
    "API": "ए पी आई", "CPU": "सी पी यू", "GPU": "जी पी यू",
    "HTML": "एच टी एम एल", "CSS": "सी एस एस",
    "JavaScript": "जावा स्क्रिप्ट", "Python": "पाइथन",
    "SQL": "एस क्यू एल", "HTTP": "एच टी टी पी",
    "HTTPS": "एच टी टी पी एस", "URL": "यू आर एल",
    "RAM": "रैम", "ROM": "रोम", "AI": "ए आई",
    "ML": "एम एल", "DNA": "डी एन ए", "NASA": "नासा",
}


@dataclass(frozen=True, slots=True)
class AudioAsset:
    scene_number: int
    part_number: int
    storage_path: str
    content_type: str
    byte_size: int
    request_id: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "scene_number": self.scene_number,
            "part_number": self.part_number,
            "storage_path": self.storage_path,
            "content_type": self.content_type,
            "byte_size": self.byte_size,
            "request_id": self.request_id,
        }


def formula_to_speech(formula: str) -> str:
    """Convert common mathematical notation into speakable Hindi-English text."""
    value = " ".join(formula.split())
    replacements = [
        (r"\s*\\pm\s*", " plus or minus "),
        (r"\s*±\s*", " plus or minus "),
        (r"\s*×\s*", " multiplied by "),
        (r"\s*\\times\s*", " multiplied by "),
        (r"\s*÷\s*", " divided by "),
        (r"\s*/\s*", " divided by "),
        (r"\s*=\s*", " equals "),
        (r"\s*\+\s*", " plus "),
        (r"\s*-\s*", " minus "),
        (r"\s*√\s*", " square root of "),
        (r"\^2\b", " squared"),
        (r"\^3\b", " cubed"),
        (r"\^(\d+)", r" to the power \1"),
    ]
    for pattern, replacement in replacements:
        value = re.sub(pattern, replacement, value)
    return re.sub(r"\s+", " ", value).strip()


def apply_pronunciation_dictionary(
    text: str,
    dictionary: Mapping[str, str] | None = None,
) -> str:
    """Replace whole technical terms only; never perform substring replacements."""
    pronunciations = {**DEFAULT_PRONUNCIATIONS, **(dictionary or {})}
    result = text
    for term in sorted(pronunciations, key=len, reverse=True):
        pronunciation = pronunciations[term]
        if not term or not pronunciation:
            continue
        result = re.sub(
            rf"(?<![\w]){re.escape(term)}(?![\w])",
            lambda _: pronunciation,
            result,
            flags=re.IGNORECASE,
        )
    return result


def prepare_speech_text(
    text: str,
    *,
    pronunciation_dictionary: Mapping[str, str] | None = None,
) -> str:
    """Expand explicitly tagged formulas and apply technical-term pronunciations."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Narration text must not be empty")

    def replace_formula(match: re.Match[str]) -> str:
        return formula_to_speech(match.group(1))

    prepared = re.sub(r"<formula>(.*?)</formula>", replace_formula, text, flags=re.IGNORECASE | re.DOTALL)
    return apply_pronunciation_dictionary(prepared, pronunciation_dictionary)


def split_text(text: str, max_chars: int = MAX_TEXT_CHARS) -> list[str]:
    """Split at sentence/word boundaries without dropping characters."""
    if max_chars < 1 or max_chars > MAX_TEXT_CHARS:
        raise ValueError(f"max_chars must be between 1 and {MAX_TEXT_CHARS}")
    remaining = " ".join(text.split()).strip()
    if not remaining:
        raise ValueError("Cannot split empty speech text")
    chunks: list[str] = []
    while len(remaining) > max_chars:
        boundary = max(
            remaining.rfind("।", 0, max_chars + 1),
            remaining.rfind(".", 0, max_chars + 1),
            remaining.rfind("?", 0, max_chars + 1),
            remaining.rfind("!", 0, max_chars + 1),
            remaining.rfind(" ", 0, max_chars + 1),
        )
        boundary = boundary + 1 if boundary > 0 else max_chars
        chunks.append(remaining[:boundary].strip())
        remaining = remaining[boundary:].strip()
    if remaining:
        chunks.append(remaining)
    if any(len(chunk) > max_chars for chunk in chunks):
        raise RuntimeError("Internal TTS chunking error")
    return chunks


class SarvamTTSService:
    """Synthesize scene narration with Sarvam Bulbul and upload each segment privately."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        pronunciation_dictionary: Mapping[str, str] | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.transport = transport
        self.pronunciation_dictionary = pronunciation_dictionary or {}

    def _require_settings(self) -> None:
        if not self.settings.sarvam_api_key:
            raise RuntimeError("SARVAM_API_KEY is not configured")
        if not self.settings.supabase_url or not self.settings.supabase_service_role_key:
            raise RuntimeError("Supabase URL and service-role key are required for audio storage")

    async def _synthesize_chunk(self, client: httpx.AsyncClient, text: str) -> tuple[bytes, str | None]:
        response = await client.post(
            SARVAM_TTS_URL,
            headers={
                "api-subscription-key": self.settings.sarvam_api_key or "",
                "Content-Type": "application/json",
            },
            json={
                "text": text,
                "language_code": self.settings.sarvam_language_code,
                "model": self.settings.sarvam_model,
                "speaker": self.settings.sarvam_speaker,
                "pace": self.settings.sarvam_pace,
                "pitch": self.settings.sarvam_pitch,
                "loudness": self.settings.sarvam_loudness,
                "temperature": self.settings.sarvam_temperature,
                "speech_sample_rate": self.settings.sarvam_sample_rate,
                "output_audio_codec": self.settings.sarvam_audio_codec,
                "enable_preprocessing": self.settings.sarvam_enable_preprocessing,
                **({"dict_id": self.settings.sarvam_dict_id} if self.settings.sarvam_dict_id else {}),
            },
        )
        response.raise_for_status()
        payload = response.json()
        audios = payload.get("audios")
        if not isinstance(audios, list) or not audios or not isinstance(audios[0], str):
            raise RuntimeError("Sarvam returned an empty or invalid audio payload")
        try:
            audio_bytes = base64.b64decode(audios[0], validate=True)
        except (binascii.Error, ValueError) as exc:
            raise RuntimeError("Sarvam returned invalid Base64 audio") from exc
        if not audio_bytes:
            raise RuntimeError("Sarvam returned an empty audio file")
        if self.settings.sarvam_audio_codec.lower() == "wav":
            if not (audio_bytes.startswith(b"RIFF") and audio_bytes[8:12] == b"WAVE"):
                raise RuntimeError("Sarvam response is not a valid WAV file")
        return audio_bytes, payload.get("request_id")

    def _content_type(self) -> str:
        return {
            "wav": "audio/wav",
            "mp3": "audio/mpeg",
            "aac": "audio/aac",
            "flac": "audio/flac",
        }.get(self.settings.sarvam_audio_codec.lower(), "application/octet-stream")

    async def _upload_audio(self, client: httpx.AsyncClient, *, path: str, audio_bytes: bytes) -> None:
        base_url = self.settings.supabase_url.rstrip("/")
        bucket = self.settings.supabase_storage_bucket
        response = await client.post(
            f"{base_url}/storage/v1/object/{bucket}/{path}",
            headers={
                "apikey": self.settings.supabase_service_role_key or "",
                "Authorization": f"Bearer {self.settings.supabase_service_role_key}",
                "Content-Type": self._content_type(),
                "x-upsert": "true",
            },
            content=audio_bytes,
        )
        response.raise_for_status()

    async def synthesize_text(self, text: str, *, storage_path: str) -> AudioAsset:
        """Synthesize one payload (up to 2,500 chars) and upload it to private Storage."""
        self._require_settings()
        prepared = prepare_speech_text(text, pronunciation_dictionary=self.pronunciation_dictionary)
        if len(prepared) > MAX_TEXT_CHARS:
            raise ValueError("Text exceeds Sarvam REST limit; use synthesize_script for automatic chunking")
        path = storage_path.strip("/")
        if not path or ".." in path.split("/"):
            raise ValueError("Invalid audio storage path")
        if "." not in path or path.rsplit(".", 1)[-1].lower() != self.settings.sarvam_audio_codec.lower():
            raise ValueError("Storage file extension must match SARVAM_AUDIO_CODEC")
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(90.0, connect=10.0),
            transport=self.transport,
        ) as client:
            audio_bytes, request_id = await self._synthesize_chunk(client, prepared)
            await self._upload_audio(client, path=path, audio_bytes=audio_bytes)
        return AudioAsset(0, 0, path, self._content_type(), len(audio_bytes), request_id)

    async def synthesize_script(self, generation_job_id: str | UUID, script: Mapping[str, Any]) -> list[dict[str, Any]]:
        """Synthesize each scene and store one private audio object per chunk."""
        self._require_settings()
        try:
            job_id = str(UUID(str(generation_job_id)))
        except ValueError as exc:
            raise ValueError("generation_job_id must be a valid UUID") from exc
        scenes = script.get("scenes")
        if not isinstance(scenes, list) or not scenes:
            raise ValueError("Script must contain a non-empty scenes array")
        assets: list[AudioAsset] = []
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(90.0, connect=10.0),
            transport=self.transport,
        ) as client:
            for index, scene in enumerate(scenes, start=1):
                if not isinstance(scene, Mapping) or not isinstance(scene.get("narration"), str):
                    raise ValueError(f"Scene {index} is missing narration")
                prepared = prepare_speech_text(
                    scene["narration"],
                    pronunciation_dictionary=self.pronunciation_dictionary,
                )
                for part_number, chunk in enumerate(split_text(prepared), start=1):
                    audio_bytes, request_id = await self._synthesize_chunk(client, chunk)
                    extension = self.settings.sarvam_audio_codec.lower()
                    path = f"{job_id}/audio/scene-{index:02d}-part-{part_number:02d}.{extension}"
                    await self._upload_audio(client, path=path, audio_bytes=audio_bytes)
                    assets.append(AudioAsset(index, part_number, path, self._content_type(), len(audio_bytes), request_id))
        logger.info("Stored %d Sarvam audio segment(s) for generation job %s", len(assets), job_id)
        return [asset.to_dict() for asset in assets]
