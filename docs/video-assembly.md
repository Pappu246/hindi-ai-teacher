# Video Assembly (Remotion + FFmpeg)

The Python VideoAssemblyService takes a fact-checked scene script and audio object metadata returned by the Sarvam TTS service. It renders scene slides with Remotion, overlays Hindi subtitles, places voice-over audio on the matching scene timeline, optionally mixes background music, exports an MP4 with FFmpeg, and uploads the MP4 + SRT to the private Supabase Storage bucket.

## Architecture

~~~text
Verified scene script + TTS audio object paths
                |
                v
        Celery task -> Redis queue
                |
                v
      VideoAssemblyService (Python)
        |          |            |
        |          |            +--> ffprobe: measure actual scene audio
        |          +---------------> FFmpeg: concatenate audio chunks
        +--------------------------> Supabase Storage: download audio
                |
                v
      Remotion renderer (Node.js)
      - scene-wise slide/diagram cards
      - Hindi subtitle overlay
      - voice-over on each scene
      - fade in/out transitions
                |
                v
      FFmpeg finalization
      - optional low-volume background music
      - H.264/AAC MP4 + faststart
                |
                v
      Supabase Storage (private)
      - {job_id}/video/final.mp4
      - {job_id}/subtitles/subtitles.hi.srt
                |
                v
      generation_jobs status = completed
~~~

## Requirements

The dedicated backend/VideoWorker.Dockerfile image installs (the API image stays lightweight):
- Node.js + npm for the Remotion renderer
- Chromium for server-side rendering
- FFmpeg + ffprobe for audio concatenation, duration probing and final MP4 muxing
- Noto Devanagari fonts for Hindi text rendering

The Remotion project lives in backend/video_renderer/. Its Remotion packages are pinned to the same version to avoid renderer/CLI package mismatches.

## Queue usage

Call this after fact-checking and TTS are complete. The audio_assets argument must be the list returned by the TTS service.

~~~python
from app.tasks.video import enqueue_video_assembly

task_id = enqueue_video_assembly(
    generation_job_id=str(job.id),
    script=verified_script,
    audio_assets=audio_assets,
    # Optional: an audio object uploaded under {job.id}/music/
    background_music_path=None,
)
~~~

The function returns the Celery task ID immediately. Rendering runs in the worker, not in the FastAPI request process. Celery tracks started/progress/failure states and retries transient HTTP/network errors up to two times. Worker concurrency defaults to one render at a time; tune VIDEO_WORKER_CONCURRENCY only after measuring memory and CPU usage.

## Input contract

- generation_job_id: valid UUID.
- script.scenes: ordered list of fact-checked scenes. Each scene needs scene_number, title, narration, on_screen_text, and visual_description.
- audio_assets: one or more objects per scene with scene_number, part_number, and a private Storage storage_path.
- Every scene must have audio. Asset paths must remain inside {generation_job_id}/audio/.
- Optional music must be stored under {generation_job_id}/music/.

## Subtitles and synchronization

- Actual audio duration is measured with ffprobe; the visual scene and its audio share that measured frame duration.
- Hindi narration is split into sentence-level subtitle cues. Cue durations are estimated proportionally from sentence character lengths and the measured scene audio duration.
- Subtitles are burned into the MP4 by Remotion and also uploaded as a standalone UTF-8 SRT file.
- This is sentence-level estimated timing, not word-level forced alignment. If precise word highlighting is required, add a speech-alignment service in a later feature.

## Visuals and transitions

The Remotion composition builds a 1920×1080 explainer slide per script scene:
- Scene title and on-screen teaching points
- Diagram-style cards connected with arrows
- Visual description from the script
- Hindi subtitle overlay
- Fade-in/fade-out transitions between scenes

This implementation creates vector/card visuals from the existing scene plan. It does not generate or fetch external images.

## Background music

Background music is optional. Upload a licensed/owned music file to the job's private music/ folder and pass its object path. FFmpeg mixes it at a conservative 8% volume and fades it out near the end. Do not use copyrighted music without the required rights.

## Output and persistence

- MP4: {job_id}/video/final.mp4
- SRT: {job_id}/subtitles/subtitles.hi.srt
- The worker updates generation_jobs.video_path, subtitles_path, and status.
- Successful jobs become completed; failures are recorded in error_message and marked failed.

The existing GET /api/topics/{id}/video endpoint returns a signed MP4 URL for completed jobs. The subtitle object path is included in the response; a signed subtitle download endpoint is a follow-up.

## Local checks

~~~bash
cd backend
pytest tests/test_video.py -q
docker compose config
~~~

To install the renderer dependencies locally:

~~~bash
cd backend/video_renderer
npm install
~~~

The unit tests cover safe job-scoped paths and subtitle cue/SRT generation. They do not run Chromium, render a real MP4, call Supabase, or verify a real TTS recording. A full integration smoke test must run in the worker image with FFmpeg, Chromium, Supabase credentials, and real scene audio.

## Known limitations

- The topic API still does not orchestrate Research → Content → Fact-check → TTS → Video end-to-end. The queue helper is ready for the pipeline orchestrator to call.
- Sentence timing is estimated; it is not forced alignment.
- Scene visuals are generated from text cards and simple vector diagrams, not image-generation assets.
- The worker currently receives script/audio metadata as Celery JSON arguments. Large payloads should move to job-row/object-storage references before scaling.
- Production rendering should be concurrency-limited and monitored for CPU/RAM consumption.
