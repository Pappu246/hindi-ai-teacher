# Ten-topic E2E acceptance suite

## What this adds

- A machine-readable matrix for Photosynthesis, Newton's Laws, Quadratic Equations,
  Linear Regression, Overfitting, DBMS Normalization, OOP Concepts, Indian
  Constitution Basics, Time and Work, and Human Digestive System.
- Offline tests that exercise the existing Pydantic script contract and class-level
  language policy for every topic.
- Reusable validators for script/citation coverage, fact-check filtering, TTS
  audio-segment coverage, SRT syntax, MP4 streams/duration, and PDF signatures.
- Negative tests for unknown citations, unsupported-claim leakage, missing audio
  scenes, invalid Storage paths, and empty audio chunks.

## Run

From the backend directory:

    pip install -r requirements.txt
    pytest tests/e2e -q

## Real-run manifest contract

A future orchestrator or a manually exported generation run can be validated by
calling the functions in validators.py. The expected manifest contains:

- topic, education_level
- script: output from ContentGenerationService
- evidence_source_ids: IDs actually retrieved for this job
- fact_check: output from FactCheckingService.verify_script
- audio_assets: output from SarvamTTSService.synthesize_script
- artifacts: local paths for video_mp4, subtitles_srt, and notes_pdf

The video validator uses ffprobe when installed. Without it, it deliberately
reports that the MP4 was not fully verified.

## Honest scope boundary

These are OFFLINE ACCEPTANCE-CONTRACT TESTS, not proof that the live
Research -> Content -> Fact-check -> TTS -> Remotion/FFmpeg -> PDF workflow has
run successfully. The repository currently has no single generation orchestrator
that invokes all stages, and the notes/PDF artifact generator is not yet present.
A true provider-backed E2E run remains blocked until those components are wired
and configured with real credentials plus a test Supabase project. Never mark a
topic as end-to-end passed based only on these offline tests.

## Dynamic scope upgrade

The topic matrix fixtures now use narration-driven estimates, not a lesson duration window. Keyword checks in `validate_script_contract` are **diagnostics only**, not semantic coverage proof. `tests/test_dynamic_pipeline.py` tests the production objective/claim-linked coverage service and mocked integrated delivery gates, including missing subtopics/scenes. None of these fixtures demonstrates a live generated lesson or real educational completeness. Run credential/budget-approved jobs and inspect the actual artifacts before claiming provider E2E acceptance.
