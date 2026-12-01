# Hindi/Hinglish TTS (Sarvam AI)

The Python service `backend.app.services.tts.SarvamTTSService` converts verified scene narration into speech using Sarvam Bulbul and stores each generated audio segment in the private Supabase Storage bucket.

## Provider contract

- REST endpoint: `POST https://api.sarvam.ai/text-to-speech`
- Authentication: `api-subscription-key` header
- Model default: `bulbul:v4-flash`
- Language: `hi-IN` (override through environment)
- REST text limit: 2,500 characters per request
- Response: Base64 audio in `audios[0]`; request ID is retained for diagnostics
- Default output: WAV
- Code-mixed Hindi/English text is supported. Write Hindi words in Devanagari and preserve English technical terms.

## Features

1. **Hindi voice-over:** scene narration is sent with an explicit language code, model and speaker.
2. **English technical terms:** mixed-script narration is preserved. A local pronunciation dictionary expands common acronyms/terms before synthesis.
3. **Formula-to-speech:** wrap formula-only spans in `<formula>...</formula>` in narration. `formula_to_speech()` converts common operators, roots, powers and equals signs into speakable phrases. It is intentionally conservative; complex LaTeX should be normalized upstream.
4. **Pronunciation dictionary:** extend `SarvamTTSService(pronunciation_dictionary={...})` for project-specific pronunciations. Optionally set `SARVAM_DICT_ID` to use a dictionary already created in Sarvam. The local map is not a remote Sarvam dictionary.
5. **Audio storage:** every scene/chunk is uploaded to the configured private bucket at `{generation_job_id}/audio/scene-NN-part-NN-CONTENT_HASH.wav`. Only object paths and metadata are returned; no public URL is created.

## Usage

```python
from app.services.tts import SarvamTTSService

audio_assets = await SarvamTTSService().synthesize_script(
    generation_job_id=job.id,
    script=verified_script,
)
# Persist audio_assets in generation job metadata before rendering.
```

For one short payload:

```python
asset = await SarvamTTSService().synthesize_text(
    "नमस्ते! API क्या है?",
    storage_path=f"{job.id}/audio/intro.wav",
)
```

The generation job ID must be a UUID. The service requires `SARVAM_API_KEY`, `SUPABASE_URL`, and `SUPABASE_SERVICE_ROLE_KEY`. The service-role key is backend-only and must never be exposed to the frontend.

## Testing

```bash
cd backend
pytest tests/test_tts.py -q
```

Tests use `httpx.MockTransport`; they do not call Sarvam or upload to a real Supabase project. A separate manual smoke test with a real key is still required to validate voice choice, pronunciation, and real bucket permissions.

## Limitations / follow-up

- Integrated via the checkpointed Celery pipeline; successful audio chunks are reused on resume.
- Video assembly measures and concatenates scene audio; subtitles currently use approximate sentence timing, not forced alignment.
- Pronunciation dictionary local overrides are exact whole-word replacements; they do not guarantee phoneme-perfect output.
- Formula conversion handles common notation, not arbitrary LaTeX.
- No live Sarvam request was made during implementation.

The stated per-request cap and configured model/speaker are inherited adapter settings, not a freshly validated provider guarantee. Confirm against the actual account before provider-backed acceptance. There is no lesson-duration cap.
