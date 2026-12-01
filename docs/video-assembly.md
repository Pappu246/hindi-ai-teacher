# Dynamic audio-driven video assembly

`SarvamTTSService` and `VideoAssemblyService` retain the existing Sarvam → Remotion → FFmpeg architecture. Neither the script schema nor renderer imposes a lesson-duration or scene-count window.

## TTS

- Hindi-English code-mixed speech follows the education-level script policy.
- `prepare_speech_text` expands tagged `<formula>...</formula>` expressions and whole-term pronunciation mappings. It is not a general LaTeX parser; inspect advanced formulas/technical speech manually.
- `iter_text_chunks` yields bounded sentence/word chunks. The current Sarvam adapter enforces **2,500 characters per request**, not per lesson. This inherited adapter setting and configured model/speaker/codec must be confirmed against the actual Sarvam account/API before rollout; no live verification was performed.
- Each successful upload has a content/configuration-addressed private path and independent DB checkpoint. A transient failed chunk retries through the task without resynthesizing already checkpointed chunks. A provider success immediately before worker death may still incur a repeated request: external exactly-once billing is not guaranteed.

## Rendering

1. Validate sequential scenes and exact, contiguous audio-part membership.
2. Stream one scene's audio parts from private Storage to temporary files; normalize/concatenate with FFmpeg using a disk manifest (no OS argument-list explosion).
3. Measure narration with ffprobe, rejecting invalid/non-finite/non-positive durations. Scene frames are `ceil(measured_seconds * 30)`; no fixed duration target.
4. Render one scene with Remotion at 1920×1080, bounded Chromium concurrency 2, scene transitions capped by that scene's frame count. `calculateVideoMetadata` uses the sum of incoming scene frame counts. The registration's one-frame placeholder is replaced by calculated metadata, not a lesson cap.
5. Checkpoint/upload each scene MP4 under a content-derived key. Retry downloads saved chunks instead of rerendering them. Progress reports actual rendered scene count.
6. FFmpeg concat-demuxer assembles independent scene renders; optional licensed background music is mixed at low volume. Storage transfers and renderer logs are file-backed/streamed. Final duration is probed and compared with the quantized scene timeline.
7. Upload MP4, Hindi SRT and WebVTT. Return original rendered scene IDs and measured duration with status `rendered`—not `completed`.
8. Orchestration validates rendered scene coverage, generates complete notes/PDF, then atomically publishes delivery.

The renderer uses simple explanatory slides/flow boxes, not arbitrary accurate mathematical diagrams or code syntax rendering. Visual instructions are checked as text; actual diagram correctness and legibility still require human review. Large on-screen formulas/code may need dedicated components.

## Subtitles

All narration sentences are retained, with character-weighted timing across each measured/quantized scene interval. Local burned-in Remotion cue props use `startFrame`/`endFrame` (the earlier snake_case mismatch is corrected). Final SRT/VTT uses the same cumulative frame-consistent timeline to avoid accumulating scene-rounding drift. Hours are supported; no subtitle truncation at a predefined lesson length.

This is **approximate sentence synchronization**, not forced alignment or word timestamps. Pronunciation expansion and speech pauses can drift within a scene. Validate real Hindi captions with audio, and add a Hindi-capable forced aligner before promising precise karaoke/word-level alignment. Browser VTT tracks need appropriate Storage CORS; captions are also burned into MP4.

## Workers, timeouts and storage

Use the VideoWorker image: Node 22, Python, Chromium, FFmpeg/ffprobe, Noto fonts, Remotion dependencies and prompt assets. Start with `VIDEO_WORKER_CONCURRENCY=1`, prefetch=1, one beat scheduler and Redis persistence. No global Celery lesson time limit is set.

`MEDIA_COMMAND_TIMEOUT_SECONDS` defaults to 1800 **per subprocess operation**, not per lesson. Timeout kills the process group, leaves prior checkpoints intact and yields retry/recoverable failure. Set it for your infrastructure after profiling. Model context/output limits fail schema validation instead of silently shortening content. Disk exhaustion fails the job with retained checkpoints; provision more ephemeral disk and resume. Final assembly still needs local disk proportional to all rendered scenes and the final output. Streaming arbitrary-duration video without disk is not implemented.

Temporary directories are cleaned on ordinary completion/exception; hard worker/container death may leave files until container cleanup. Configure scratch-volume cleanup only for inactive old directories. Remote job chunks intentionally persist for resume; set a reviewed job-aware retention policy. Never clear active job directories or the whole private bucket.

The legacy `assemble_video` task is retained for compatibility but only returns rendered artifacts now; use `generate_topic` for gated delivery. Live rendering/provider integration, worker-kill recovery and resource-load testing remain outstanding.

PDF notes preserve narration, visible explanations and source metadata rather than generating an unverified summary. Noto Hindi/Latin fonts and optional `PDF_MATH_FONT` are checked for character coverage; missing mathematical/other glyphs fail recoverably instead of silently disappearing from a delivered PDF. Configure appropriate fonts and resume if this gate fails. Diagrams in current notes are textual visual explanations, not embedded custom diagram images.
