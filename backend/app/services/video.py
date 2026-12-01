"""Scene-wise Remotion rendering, Hindi subtitles, FFmpeg finishing and private Storage upload."""
from __future__ import annotations

import asyncio
import json
import logging
import re
import shutil
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any, Mapping, Sequence
from uuid import UUID

import asyncpg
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
        process = await asyncio.create_subprocess_exec(
            *args, cwd=str(cwd) if cwd else None,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await process.communicate()
        if process.returncode != 0:
            message = stderr.decode("utf-8", errors="replace")[-5000:]
            raise RuntimeError(f"Command failed ({process.returncode}): {args[0]}: {message}")
        return stdout.decode("utf-8", errors="replace")

    async def _download_object(self, client: httpx.AsyncClient, path: str, destination: Path) -> None:
        response = await client.get(
            f"{self.settings.supabase_url.rstrip('/')}/storage/v1/object/{self.settings.supabase_storage_bucket}/{path}",
            headers={
                "apikey": self.settings.supabase_service_role_key or "",
                "Authorization": f"Bearer {self.settings.supabase_service_role_key}",
            },
        )
        response.raise_for_status()
        destination.write_bytes(response.content)

    async def _upload_object(self, client: httpx.AsyncClient, path: str, source: Path, content_type: str) -> None:
        response = await client.post(
            f"{self.settings.supabase_url.rstrip('/')}/storage/v1/object/{self.settings.supabase_storage_bucket}/{path}",
            headers={
                "apikey": self.settings.supabase_service_role_key or "",
                "Authorization": f"Bearer {self.settings.supabase_service_role_key}",
                "Content-Type": content_type,
                "x-upsert": "true",
            },
            content=source.read_bytes(),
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
        if duration <= 0:
            raise RuntimeError(f"Media file {media_path.name} has no playable duration")
        return duration

    async def _concat_scene_audio(self, parts: list[Path], destination: Path) -> None:
        if len(parts) == 1:
            destination.write_bytes(parts[0].read_bytes())
            return
        args: list[str] = ["ffmpeg", "-y"]
        for part in parts:
            args.extend(["-i", str(part)])
        inputs = "".join(f"[{index}:a:0]" for index in range(len(parts)))
        args.extend(["-filter_complex", f"{inputs}concat=n={len(parts)}:v=0:a=1[out]", "-map", "[out]", "-c:a", "pcm_s16le", str(destination)])
        await self._run(*args)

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
        *, background_music_path: str | None = None,
    ) -> dict[str, Any]:
        """Build MP4 + SRT, upload both privately, and persist artifact paths."""
        self._require_settings()
        job_id = str(UUID(str(generation_job_id)))
        scenes = script.get("scenes")
        if not isinstance(scenes, list) or not scenes:
            raise ValueError("Verified script must contain a non-empty scenes array")
        if not audio_assets:
            raise ValueError("At least one TTS audio asset is required")

        assets_by_scene: dict[int, list[tuple[int, str]]] = {}
        seen_parts: set[tuple[int, int]] = set()
        for asset in audio_assets:
            scene_number = int(asset.get("scene_number", 0))
            part_number = int(asset.get("part_number", 0))
            path = _safe_storage_path(job_id, str(asset.get("storage_path") or ""), kind="audio")
            if scene_number < 1 or part_number < 1 or (scene_number, part_number) in seen_parts:
                raise ValueError("Audio scene/part numbers must be positive and unique")
            seen_parts.add((scene_number, part_number))
            assets_by_scene.setdefault(scene_number, []).append((part_number, path))

        expected = {int(scene.get("scene_number", index + 1)) for index, scene in enumerate(scenes)}
        if set(assets_by_scene) != expected:
            raise ValueError("Audio assets must cover every script scene exactly")
        for scene_number, scene_parts in assets_by_scene.items():
            part_numbers = sorted(part_number for part_number, _ in scene_parts)
            if part_numbers != list(range(1, len(part_numbers) + 1)):
                raise ValueError(f"Audio chunk numbers for scene {scene_number} must be contiguous from 1")
        if background_music_path:
            background_music_path = _safe_storage_path(job_id, background_music_path, kind="music")

        async with asyncpg.create_pool(dsn=self.settings.supabase_db_url, min_size=1, max_size=2, command_timeout=30, ssl="require") as pool:
            async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=15.0), transport=self.transport) as client:
                job_exists = await pool.fetchval(
                    "SELECT EXISTS(SELECT 1 FROM public.generation_jobs WHERE id=$1)",
                    UUID(job_id),
                )
                if not job_exists:
                    raise ValueError("Generation job does not exist")
                await pool.execute(
                    "UPDATE public.generation_jobs SET status='rendering', error_message=NULL, updated_at=now() WHERE id=$1",
                    UUID(job_id),
                )
                try:
                    public_dir = VIDEO_RENDERER_DIR / "public"
                    public_dir.mkdir(parents=True, exist_ok=True)
                    with tempfile.TemporaryDirectory(prefix=f"render-{job_id[:8]}-", dir=public_dir) as public_temp:
                        with tempfile.TemporaryDirectory(prefix=f"hat-video-{job_id[:8]}-") as temp_dir:
                            workdir = Path(temp_dir)
                            asset_dir = Path(public_temp)
                            render_scenes: list[dict[str, Any]] = []
                            scene_durations: list[float] = []
                            for index, scene in enumerate(scenes, start=1):
                                scene_number = int(scene.get("scene_number", index))
                                parts = sorted(assets_by_scene[scene_number], key=lambda item: item[0])
                                local_parts = []
                                for part_number, storage_path in parts:
                                    local = workdir / f"scene-{scene_number:02d}-part-{part_number:02d}.audio"
                                    await self._download_object(client, storage_path, local)
                                    local_parts.append(local)
                                audio_extension = Path(parts[0][1]).suffix or ".wav"
                                scene_audio = workdir / f"scene-{scene_number:02d}{audio_extension if len(parts) == 1 else '.wav'}"
                                await self._concat_scene_audio(local_parts, scene_audio)
                                duration = await self._media_duration(scene_audio)
                                scene_durations.append(duration)
                                browser_audio = asset_dir / f"scene-{scene_number:02d}{scene_audio.suffix}"
                                shutil.copyfile(scene_audio, browser_audio)
                                render_scenes.append({
                                    "sceneNumber": scene_number,
                                    "title": str(scene.get("title") or f"Scene {scene_number}"),
                                    "onScreenText": [str(item) for item in scene.get("on_screen_text", [])[:6]],
                                    "visualDescription": str(scene.get("visual_description") or ""),
                                    "audioSrc": browser_audio.relative_to(public_dir).as_posix(),
                                    "durationInFrames": max(1, round(duration * FPS)),
                                })
    
                            cues = build_subtitle_cues(scenes, scene_durations)
                            srt_path = workdir / "subtitles.hi.srt"
                            srt_path.write_text(cues_to_srt(cues), encoding="utf-8")
                            props = {"fps": FPS, "scenes": render_scenes, "subtitles": cues, "transitionFrames": TRANSITION_FRAMES}
                            props_path = workdir / "render-props.json"
                            props_path.write_text(json.dumps(props, ensure_ascii=False), encoding="utf-8")
                            rendered_path = workdir / "remotion-render.mp4"
                            final_path = workdir / "final-video.mp4"
                            await self._render_remotion(props_path, rendered_path)
    
                            music_path = None
                            if background_music_path:
                                music_path = workdir / "background-music.audio"
                                await self._download_object(client, background_music_path, music_path)
                            await self._finish_with_ffmpeg(rendered_path, final_path, music_path, sum(scene_durations))
                            final_duration = await self._media_duration(final_path)
                            if not final_path.is_file() or final_path.stat().st_size < 1024:
                                raise RuntimeError("FFmpeg did not produce a valid MP4 artifact")
    
                            video_path = f"{job_id}/video/final.mp4"
                            subtitles_path = f"{job_id}/subtitles/subtitles.hi.srt"
                            await self._upload_object(client, video_path, final_path, "video/mp4")
                            await self._upload_object(client, subtitles_path, srt_path, "application/x-subrip")

                    await pool.execute(
                        "UPDATE public.generation_jobs SET status='completed', video_path=$2, subtitles_path=$3, error_message=NULL, updated_at=now() WHERE id=$1",
                        UUID(job_id), video_path, subtitles_path,
                    )
                    result = {
                        "generation_job_id": job_id, "status": "completed",
                        "video_path": video_path, "subtitles_path": subtitles_path,
                        "duration_seconds": round(final_duration, 2),
                    }
                    logger.info("Video assembly completed for job %s", job_id)
                    return result
                except Exception as exc:
                    await pool.execute(
                        "UPDATE public.generation_jobs SET status='failed', error_message=$2, updated_at=now() WHERE id=$1",
                        UUID(job_id), str(exc)[:1000],
                    )
                    logger.exception("Video assembly failed for job %s", job_id)
                    raise
