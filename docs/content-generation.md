# Hindi Teacher Script Generation

## Input contract

The service accepts one topic, one supported education level, and retrieved evidence records. Every evidence record must include a stable `source_id`, title, URL, publisher, and extracted evidence text. Incomplete records are ignored; generation fails if no complete record remains.

## Class-wise language policy

- Class 6–8: simple Hindi; minimal English technical terms; notes in Hindi with essential English keywords.
- Class 9–10: simple Hindi; standard technical terms remain English; notes use Hindi explanations with English keywords.
- Class 11–12: Hindi explanation; technical terms, symbols, and formulas remain in English notation.
- Graduation/B.Tech: Hinglish explanation; precise English terminology; definitions, formulas, code, and notes remain in English with Hindi explanations.

The policy is generated in application code, passed to the model, and checked against the returned JSON. A mismatched policy or education level is rejected.

## Output contract

Pydantic validates the model response before it leaves the service:
- topic, education level and language policy;
- positive content-based duration estimate, with no duration ceiling;
- one or more sequential scenes, with no scene-count ceiling;
- per scene: title, narration, on-screen text, visual description, duration, and one or more citation IDs;
- scene estimates sum to the lesson estimate (10-second estimate-consistency tolerance; measured audio replaces estimates during rendering);
- exactly three revision questions, each with answer and explanation;
- citations mapped to the original retrieved evidence records.

Every scene must cite at least one supplied source. Unknown or invented citation IDs cause validation failure. Citation titles, URLs, and publishers are copied from input evidence rather than trusted from model output.

## Provider configuration

The initial adapter uses the OpenAI Chat Completions JSON mode. Configure `CONTENT_PROVIDER=openai`, `OPENAI_API_KEY`, `OPENAI_BASE_URL=https://api.openai.com/v1`, and `CONTENT_MODEL=gpt-4.1-mini`. Only OpenAI is implemented in this feature; unsupported provider values fail explicitly. Gemini and Anthropic adapters are future work.

## Service usage

```python
script = await ContentGenerationService().generate_script(
    topic="Photosynthesis",
    education_level="class_9_10",
    evidence_sources=[
        {
            "source_id": "research-source-uuid",
            "title": "NCERT Science",
            "url": "https://ncert.nic.in/...",
            "publisher": "NCERT",
            "content": "Retrieved evidence passage...",
        }
    ],
)
```

## Integration and limits

The checkpointed pipeline supplies each planned subtopic scope via `scope=` and integrates research, fact checking, semantic coverage, TTS, rendering and complete notes/PDF. See architecture.md. Provider context/output limits can still reject an oversized subtopic response; failure retains successful other stages and does not silently shorten content. Automatic recursive context subdivision is future work.

`backend/prompts/` is the runtime prompt package copied into images; root `prompts/` is retained for compatibility and synchronized by a test. Update both copies together.
