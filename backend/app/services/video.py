"""Scene-wise Remotion rendering, Hindi subtitles, FFmpeg finishing and private Storage upload."""
from __future__ import annotations

import asyncio
import json
import math
import os
import signal
import logging
import hashlib
import re
import shutil
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any, Mapping, Sequence
from uuid import UUID

import httpx

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)
VIDEO_RENDERER_DIR = Path(__file__).resolve().parents[2] / "video_renderer"
FPS = 30
TRANSITION_FRAMES = 12


def _safe_storage_path(job_id: str, value: str, *, kind: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9._/-]+", value):
        raise ValueError("Storage object path contains unsupported characters")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise ValueError("Unsafe Storage object path")
    expected_prefix = f"{job_id}/{kind}/"
    normalized = str(path)
    if not normalized.startswith(expected_prefix):
        raise ValueError(f"Storage path must be inside {expected_prefix}")
    return normalized


def _missing_object(error: httpx.HTTPStatusError) -> bool:
    if error.response.status_code == 404:
        return True
    # Some Storage gateways wrap object absence in HTTP 400. Require the
    # explicit structured not_found code, never infer absence from prose.
    if error.response.status_code == 400:
        try:
            payload = error.response.json()
        except ValueError:
            return False
        return (isinstance(payload, dict) and str(payload.get("statusCode")) == "404"
                and payload.get("error") == "not_found")
    return False


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[।.!?])\s+", " ".join(text.split()))
    return [part.strip() for part in parts if part.strip()] or [text.strip()]


def build_subtitle_cues(scenes: Sequence[Mapping[str, Any]], scene_durations: Sequence[float], *, fps: int = FPS) -> list[dict[str, Any]]:
    """Create sentence-level Hindi subtitle cues using narration-weighted timing."""
    if len(scenes) != len(scene_durations):
        raise ValueError("Every scene must have a measured audio duration")
    cues: list[dict[str, Any]] = []
    cursor = 0.0
    for scene, duration in zip(scenes, scene_durations, strict=True):
        narration = str(scene.get("narration") or "").strip()
        if not narration or duration <= 0:
            raise ValueError("Scene narration and positive audio duration are required")
        sentences = _sentences(narration)
        weights = [max(1, len(sentence)) for sentence in sentences]
        total_weight = sum(weights)
        elapsed = 0.0
        for sentence, weight in zip(sentences, weights, strict=True):
            start = cursor + elapsed
            elapsed += duration * weight / total_weight
            end = cursor + elapsed
            cues.append({
                "start_seconds": round(start, 3),
                "end_seconds": round(end, 3),
                "start_frame": round(start * fps),
                "end_frame": max(round(start * fps) + 1, round(end * fps)),
                "text": sentence,
            })
        cursor += duration
    return cues


def _srt_timestamp(seconds: float) -> str:
    milliseconds = max(0, round(seconds * 1000))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    whole_seconds, millis = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{whole_seconds:02},{millis:03}"


def cues_to_srt(cues: Sequence[Mapping[str, Any]]) -> str:
    blocks = []
    for index, cue in enumerate(cues, start=1):
        blocks.append(
            f"{index}\n{_srt_timestamp(float(cue['start_seconds']))} --> "
            f"{_srt_timestamp(float(cue['end_seconds']))}\n{cue['text']}"
        )
    return "\n\n".join(blocks) + ("\n" if blocks else "")


class VideoAssemblyService:
    """Render visual scenes with Remotion and finalize audio/video with FFmpeg."""

    def __init__(self, settings: Settings | None = None, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.settings = settings or get_settings()
        self.transport = transport

    def _require_settings(self) -> None:
        if not self.settings.supabase_url or not self.settings.supabase_service_role_key:
            raise RuntimeError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required")
        if not self.settings.supabase_db_url:
            raise RuntimeError("SUPABASE_DB_URL is required to persist video job status")
        if not (VIDEO_RENDERER_DIR / "render.mjs").is_file():
            raise RuntimeError("Remotion renderer project is missing from the worker image")

    async def _run(self, *args: str, cwd: Path | None = None) -> str:
        # File-backed output avoids accumulating long renderer logs in worker memory.
        with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
            process = await asyncio.create_subprocess_exec(
                *args, cwd=str(cwd) if cwd else None, stdout=stdout, stderr=stderr, start_new_session=True,
            )
            try:
                await asyncio.wait_for(process.wait(), timeout=float(os.getenv("MEDIA_COMMAND_TIMEOUT_SECONDS", "1800")))
            except (TimeoutError, asyncio.CancelledError):
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                await process.wait()
                raise
            stderr.seek(max(0, stderr.tell() - 5000))
            if process.returncode != 0:
                raise RuntimeError(f"Command failed ({process.returncode}): {args[0]}: {stderr.read().decode(errors='replace')}")
            stdout.seek(0)
            return stdout.read(65536).decode(errors="replace")

    async def _download_object(self, client: httpx.AsyncClient, path: str, destination: Path) -> None:
        async with client.stream("GET",
            f"{self.settings.supabase_url.rstrip('/')}/storage/v1/object/{self.settings.supabase_storage_bucket}/{path}",
            headers={"Authorization": f"Bearer {self.settings.supabase_service_role_key}",
                     "apikey": self.settings.supabase_service_role_key or ""},
        ) as response:
            if response.is_error:
                # Retain structured Storage error metadata after the streaming
                # response closes, so wrapped object-not-found can be classified.
                await response.aread()
            response.raise_for_status()
            with destination.open("wb") as output:
                async for chunk in response.aiter_bytes():
                    output.write(chunk)

    async def _upload_object(self, client: httpx.AsyncClient, path: str, source: Path, content_type: str) -> None:
        async def chunks():
            with source.open("rb") as stream:
                while chunk := stream.read(1024 * 1024):
                    yield chunk
        response = await client.post(
            f"{self.settings.supabase_url.rstrip('/')}/storage/v1/object/{self.settings.supabase_storage_bucket}/{path}",
            headers={
                "apikey": self.settings.supabase_service_role_key or "",
                "Authorization": f"Bearer {self.settings.supabase_service_role_key}",
                "Content-Type": content_type,
                "x-upsert": "true",
            },
            content=chunks(),
        )
        response.raise_for_status()

    async def _media_duration(self, media_path: Path) -> float:
        output = await self._run(
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(media_path),
        )
        try:
            duration = float(output.strip())
        except ValueError as exc:
            raise RuntimeError(f"ffprobe returned an invalid duration for {media_path.name}") from exc
        if not math.isfinite(duration) or duration <= 0:
            raise RuntimeError(f"Media file {media_path.name} has no playable duration")
        return duration

    async def _validate_av_streams(self, path: Path) -> None:
        metadata = json.loads(await self._run("ffprobe", "-v", "error", "-show_entries",
            "stream=codec_type", "-of", "json", str(path)))
        kinds = {stream.get("codec_type") for stream in metadata.get("streams", [])}
        if not {"video", "audio"}.issubset(kinds):
            raise RuntimeError("Final artifact must contain playable audio and video streams")

    async def _restore_cached_render(self, client, job_id, result, destination) -> bool:
        try:
            path = _safe_storage_path(job_id, result["storage_path"], kind="video")
            expected_duration = float(result["duration"])
            if not math.isfinite(expected_duration) or expected_duration <= 0:
                return False
        except (KeyError, TypeError, ValueError):
            return False
        try:
            await self._download_object(client, path, destination)
        except httpx.HTTPStatusError as exc:
            # Missing is recoverable; auth, rate limits and outages
            # must propagate, never trigger expensive re-render loops.
            if not _missing_object(exc):
                raise
            destination.unlink(missing_ok=True)
            return False
        try:
            await self._validate_av_streams(destination)
            measured = await self._media_duration(destination)
            if abs(measured - expected_duration) > max(0.25, 1 / FPS):
                return False
            await self._run("ffmpeg", "-v", "error", "-xerror", "-i", str(destination),
                            "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-")
        except (RuntimeError, ValueError):
            destination.unlink(missing_ok=True)
            return False
        return True

    async def validate_delivery(self, job_id: str, result: dict) -> bool:
        """Do not let the outer video checkpoint bypass scene repair entirely."""
        self._require_settings()
        if not isinstance(result, dict):
            return False
        with tempfile.TemporaryDirectory(prefix="hat-validate-") as temporary:
            work = Path(temporary)
            async with httpx.AsyncClient(timeout=120, transport=self.transport) as client:
                if not await self._restore_cached_render(client, job_id,
                        {"storage_path": result.get("video_path"), "duration": result.get("duration_seconds")},
                        work / "final.mp4"):
                    return False
                for key, prefix in [("subtitles_path", "1\n"), ("subtitles_vtt_path", "WEBVTT\n")]:
                    try:
                        path = _safe_storage_path(job_id, result[key], kind="subtitles")
                    except (KeyError, TypeError, ValueError):
                        return False
                    destination = work / key
                    try:
                        await self._download_object(client, path, destination)
                    except httpx.HTTPStatusError as exc:
                        if not _missing_object(exc):
                            raise
                        return False
                    try:
                        text = destination.read_text(encoding="utf-8")
                    except UnicodeError:
                        return False
                    if not text.startswith(prefix) or " --> " not in text:
                        return False
        return True

    async def _concat_scene_audio(self, parts: list[Path], destination: Path) -> None:
        if len(parts) == 1:
            shutil.copyfile(parts[0], destination)
            return
        manifest = destination.with_suffix(".concat.txt")
        manifest.write_text("".join(f"file '{part.as_posix()}'\n" for part in parts), encoding="utf-8")
        await self._run("ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(manifest),
                        "-c:a", "pcm_s16le", str(destination))

    async def _render_remotion(self, props_path: Path, output_path: Path) -> None:
        await self._run("node", "render.mjs", str(props_path), str(output_path), cwd=VIDEO_RENDERER_DIR)

    async def _finish_with_ffmpeg(self, rendered: Path, final_output: Path, music: Path | None, duration: float) -> None:
        if music is None:
            await self._run(
                "ffmpeg", "-y", "-i", str(rendered), "-map", "0:v:0", "-map", "0:a:0?",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(final_output),
            )
            return
        fade_start = max(0.0, duration - 2.0)
        filter_complex = (
            f"[1:a]volume=0.08,afade=t=out:st={fade_start:.3f}:d=2.0[music];"
            "[0:a][music]amix=inputs=2:duration=first:dropout_transition=2[aout]"
        )
        await self._run(
            "ffmpeg", "-y", "-i", str(rendered), "-stream_loop", "-1", "-i", str(music),
            "-filter_complex", filter_complex, "-map", "0:v:0", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest",
            "-movflags", "+faststart", str(final_output),
        )

    async def assemble_and_store(
        self, generation_job_id: str, script: Mapping[str, Any], audio_assets: Sequence[Mapping[str, Any]],
        *, background_music_path: str | None = None, checkpoint: Any = None,
    ) -> dict[str, Any]:
        """Render one scene at a time, checkpoint private MP4 chunks, stream final assembly.

        Does NOT publish completed status: only the coverage/notes delivery gate may do so.
        """
        self._require_settings()
        job_id = str(UUID(str(generation_job_id)))
        scenes = script.get("scenes")
        if not isinstance(scenes, list) or not scenes:
            raise ValueError("Verified script must contain a non-empty scenes array")
        numbers = [s["scene_number"] for s in scenes]
        if numbers != list(range(1, len(scenes)+1)):
            raise ValueError("Scene numbers must be sequential")
        grouped: dict[int, list[Mapping[str, Any]]] = {}
        for asset in audio_assets:
            _safe_storage_path(job_id, str(asset["storage_path"]), kind="audio")
            grouped.setdefault(int(asset["scene_number"]), []).append(asset)
        if set(grouped) != set(numbers):
            raise ValueError("Audio assets must cover every script scene exactly")
        for parts in grouped.values():
            if sorted(int(p["part_number"]) for p in parts) != list(range(1, len(parts)+1)):
                raise ValueError("Audio parts must be unique and contiguous")
        public_dir = VIDEO_RENDERER_DIR / "public"
        public_dir.mkdir(parents=True, exist_ok=True)
        async with httpx.AsyncClient(timeout=120, transport=self.transport) as client:
            with tempfile.TemporaryDirectory(prefix="hat-render-", dir=public_dir) as public_temp, tempfile.TemporaryDirectory(prefix="hat-video-") as temporary:
                work = Path(temporary)
                assets = Path(public_temp)
                rendered_parts, durations = [], []
                for scene in scenes:
                    number = scene["scene_number"]
                    destination = work / f"render-{number}.mp4"
                    async def render_scene():
                        parts = []
                        for asset in sorted(grouped[number], key=lambda p: p["part_number"]):
                            path = work / f"audio-{number}-{asset['part_number']}"
                            await self._download_object(client, asset["storage_path"], path)
                            parts.append(path)
                        audio = assets / f"scene-{number}.wav"
                        # Always normalize input codec, including single compressed parts.
                        if len(parts) == 1:
                            await self._run("ffmpeg", "-y", "-i", str(parts[0]), "-c:a", "pcm_s16le", str(audio))
                        else:
                            await self._concat_scene_audio(parts, audio)
                        duration = await self._media_duration(audio)
                        frames = max(1, math.ceil(duration * FPS))
                        quantized = frames / FPS
                        cues = build_subtitle_cues([scene], [quantized])
                        props = {"fps": FPS, "transitionFrames": TRANSITION_FRAMES,
                            "scenes": [{"sceneNumber": number, "title": scene["title"],
                                "onScreenText": scene["on_screen_text"], "visualDescription": scene["visual_description"],
                                "audioSrc": audio.relative_to(public_dir).as_posix(), "durationInFrames": frames}],
                            "subtitles": [{"startFrame": c["start_frame"], "endFrame": c["end_frame"], "text": c["text"]} for c in cues]}
                        props_path = work / f"props-{number}.json"
                        props_path.write_text(json.dumps(props, ensure_ascii=False), encoding="utf-8")
                        await self._render_remotion(props_path, destination)
                        digest = hashlib.sha256(json.dumps([scene, grouped[number]], sort_keys=True).encode()).hexdigest()[:24]
                        storage_path = f"{job_id}/video/chunk-{number}-{digest}.mp4"
                        await self._upload_object(client, storage_path, destination, "video/mp4")
                        for path in [*parts, audio]:
                            path.unlink(missing_ok=True)
                        return {"storage_path": storage_path, "duration": quantized}
                    async def validate_cached(result):
                        return await self._restore_cached_render(client, job_id, result, destination)

                    if checkpoint:
                        result = await checkpoint.cached(f"render/{number}", [scene, grouped[number]], render_scene,
                                                         validate=validate_cached)
                        await checkpoint.store.progress("rendering", {"rendered_scenes": number, "total_scenes": len(scenes)})
                    else:
                        result = await render_scene()
                    durations.append(result["duration"])
                    rendered_parts.append(destination)
                manifest = work / "video.concat.txt"
                manifest.write_text("".join(f"file '{part.as_posix()}'\n" for part in rendered_parts), encoding="utf-8")
                assembled = work / "assembled.mp4"
                await self._run("ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(manifest),
                                "-c", "copy", str(assembled))
                music = None
                if background_music_path:
                    _safe_storage_path(job_id, background_music_path, kind="music")
                    music = work / "music.audio"
                    await self._download_object(client, background_music_path, music)
                final = work / "final.mp4"
                await self._finish_with_ffmpeg(assembled, final, music, sum(durations))
                duration = await self._media_duration(final)
                await self._validate_av_streams(final)
                if abs(duration - sum(durations)) > max(0.25, len(scenes) / FPS):
                    raise RuntimeError("Rendered duration does not match measured scene timeline")
                cues = build_subtitle_cues(scenes, durations)
                srt = work / "subtitles.hi.srt"
                srt.write_text(cues_to_srt(cues), encoding="utf-8")
                vtt = work / "subtitles.hi.vtt"
                vtt.write_text("WEBVTT\n\n" + "\n\n".join(
                    f"{_srt_timestamp(c['start_seconds']).replace(',', '.')} --> {_srt_timestamp(c['end_seconds']).replace(',', '.')}\n{c['text']}" for c in cues), encoding="utf-8")
                video_path = f"{job_id}/video/final.mp4"
                subtitles_path = f"{job_id}/subtitles/subtitles.hi.srt"
                vtt_path = f"{job_id}/subtitles/subtitles.hi.vtt"
                await self._upload_object(client, video_path, final, "video/mp4")
                await self._upload_object(client, subtitles_path, srt, "application/x-subrip")
                await self._upload_object(client, vtt_path, vtt, "text/vtt")
        return {"generation_job_id": job_id, "video_path": video_path, "subtitles_path": subtitles_path,
                "subtitles_vtt_path": vtt_path, "duration_seconds": duration,
                "rendered_scene_numbers": numbers, "status": "rendered"}
