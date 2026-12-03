"""Evidence-grounded Hindi teacher script generation."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Mapping, Sequence

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


class LanguagePolicy(BaseModel):
    explanation_language: str
    technical_terms: str
    notes_language: str
    style: str


class Scene(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subtopic_id: str | None = None
    scene_number: int = Field(ge=1)
    title: str = Field(min_length=2, max_length=120)
    narration: str = Field(min_length=20)
    on_screen_text: list[str] = Field(min_length=1, max_length=6)
    visual_description: str = Field(min_length=5, max_length=500)
    duration_seconds: int = Field(gt=0)
    citation_ids: list[str] = Field(min_length=1)


class RevisionQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=8, max_length=300)
    answer: str = Field(min_length=1, max_length=500)
    explanation: str = Field(min_length=5, max_length=500)


class GeneratedScript(BaseModel):
    model_config = ConfigDict(extra="forbid")

    topic: str = Field(min_length=2, max_length=240)
    education_level: str
    language_mode: str = "hi-en"
    language_policy: LanguagePolicy
    estimated_duration_seconds: int = Field(gt=0)
    scenes: list[Scene] = Field(min_length=1)
    citations: list[dict[str, str]] = Field(default_factory=list)
    revision_questions: list[RevisionQuestion] = Field(min_length=3, max_length=3)

    @model_validator(mode="after")
    def validate_scene_order_and_duration(self) -> "GeneratedScript":
        numbers = [scene.scene_number for scene in self.scenes]
        if numbers != list(range(1, len(self.scenes) + 1)):
            raise ValueError("Scene numbers must be sequential starting at 1")
        scene_duration = sum(scene.duration_seconds for scene in self.scenes)
        expected_policy = apply_language_mode(
            get_language_policy(self.education_level), self.language_mode
        )
        if self.language_policy != expected_policy:
            raise ValueError("Language policy does not match education level and language mode")
        if abs(scene_duration - self.estimated_duration_seconds) > 10:
            raise ValueError("Estimated duration must match total scene duration within 10 seconds")
        return self


LANGUAGE_POLICIES: dict[str, LanguagePolicy] = {
    "class_6_8": LanguagePolicy(
        explanation_language="Simple Hindi",
        technical_terms="Very limited English; explain unavoidable terms in Hindi",
        notes_language="Hindi with essential English keywords",
        style="Short sentences, familiar examples, no assumed prior knowledge",
    ),
    "class_9_10": LanguagePolicy(
        explanation_language="Simple Hindi",
        technical_terms="Keep standard scientific and technical terms in English",
        notes_language="Hindi explanation with English technical keywords",
        style="Step-by-step school-level explanation with relatable examples",
    ),
    "class_11_12": LanguagePolicy(
        explanation_language="Hindi",
        technical_terms="Keep technical terms, symbols, and formulas in English notation",
        notes_language="Hindi-English mix; preserve formulas and keywords in English",
        style="Conceptual depth suitable for senior secondary students",
    ),
    "graduation": LanguagePolicy(
        explanation_language="Hinglish",
        technical_terms="Use precise English technical terminology",
        notes_language="English definitions, formulas, code, and notes with Hindi explanations",
        style="Accurate undergraduate-level explanation; do not oversimplify formal concepts",
    ),
}


def get_language_policy(education_level: str) -> LanguagePolicy:
    """Return the fixed product language policy for a supported student level."""
    try:
        return LANGUAGE_POLICIES[education_level].model_copy(deep=True)
    except KeyError as exc:
        raise ValueError(f"Unsupported education level: {education_level}") from exc


# Student-selected language mode adjustments. "hi-en" keeps the level default;
# "hi" favours pure Hindi; "hinglish" favours natural Hinglish. Technical terms
# and style remain level-appropriate.
LANGUAGE_MODE_OVERRIDES: dict[str, dict[str, str]] = {
    "hi-en": {},
    "hi": {
        "explanation_language": "Hindi",
        "notes_language": "Hindi with essential English keywords",
    },
    "hinglish": {
        "explanation_language": "Hinglish",
        "notes_language": "Hinglish with English technical keywords",
    },
}


def apply_language_mode(policy: LanguagePolicy, language_mode: str) -> LanguagePolicy:
    """Adjust a level policy by the student-selected language mode."""
    overrides = LANGUAGE_MODE_OVERRIDES.get(language_mode)
    if overrides is None:
        raise ValueError(f"Unsupported language mode: {language_mode}")
    if not overrides:
        return policy.model_copy(deep=True)
    return policy.model_copy(update=overrides)


def _prepare_evidence(sources: Sequence[Mapping[str, Any]]) -> tuple[list[dict[str, str]], set[str]]:
    prepared: list[dict[str, str]] = []
    seen: set[str] = set()
    for source in sources:
        source_id = str(source.get("source_id") or source.get("citation_id") or "").strip()
        title = str(source.get("title") or source.get("source_title") or "").strip()
        url = str(source.get("url") or source.get("source_url") or "").strip()
        content = str(source.get("content") or source.get("extracted_content") or "").strip()
        publisher = str(source.get("publisher") or "").strip()
        if not source_id or not title or not url or not content:
            continue
        if source_id in seen:
            continue
        seen.add(source_id)
        prepared.append({
            "source_id": source_id,
            "title": title[:300],
            "url": url[:2000],
            "publisher": publisher[:200],
            "evidence": content[:6000],
        })
    if not prepared:
        raise ValueError("At least one complete evidence source with a stable source_id is required")
    return prepared, seen


def _prompt_text() -> str:
    prompt_path = Path(__file__).resolve().parents[2] / "prompts" / "teacher_prompt.txt"
    try:
        return prompt_path.read_text(encoding="utf-8")
    except OSError as exc:
        logger.exception("Unable to load teacher prompt from %s", prompt_path)
        raise RuntimeError("Teacher prompt file is unavailable") from exc


def _validate_citations(script: GeneratedScript, evidence_ids: set[str]) -> GeneratedScript:
    used: set[str] = set()
    for scene in script.scenes:
        unknown = set(scene.citation_ids) - evidence_ids
        if unknown:
            raise ValueError(f"Scene {scene.scene_number} references unknown citation IDs: {sorted(unknown)}")
        used.update(scene.citation_ids)
    if not used:
        raise ValueError("Generated script must cite retrieved evidence")
    return script


def _validate_formula_tags(script: GeneratedScript) -> GeneratedScript:
    """Formula tags must be balanced and non-empty so TTS can pronounce them."""
    for scene in script.scenes:
        narration = scene.narration
        if narration.count("<formula>") != narration.count("</formula>"):
            raise ValueError(f"Scene {scene.scene_number} has unbalanced <formula> tags")
        for start, end in _formula_spans(narration):
            inner = narration[start:end]
            if not inner.strip():
                raise ValueError(f"Scene {scene.scene_number} has an empty <formula> tag")
    return script


def _formula_spans(text: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    cursor = 0
    while True:
        start = text.find("<formula>", cursor)
        if start == -1:
            return spans
        end = text.find("</formula>", start)
        if end == -1:
            return spans
        spans.append((start + len("<formula>"), end))
        cursor = end + len("</formula>")


class ContentGenerationService:
    """Generate and validate a scene-wise teacher script using an OpenAI-compatible API."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        prompt: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.prompt = prompt
        self.transport = transport

    async def generate_script(
        self,
        topic: str,
        education_level: str,
        evidence_sources: Sequence[Mapping[str, Any]],
        *, scope: Mapping[str, Any] | None = None,
        language_mode: str = "hi-en",
    ) -> dict[str, Any]:
        clean_topic = " ".join(topic.split()).strip()
        if len(clean_topic) < 2:
            raise ValueError("Topic must contain at least two non-whitespace characters")
        policy = apply_language_mode(get_language_policy(education_level), language_mode)
        evidence, evidence_ids = _prepare_evidence(evidence_sources)
        if self.settings.content_provider.lower() != "openai":
            raise ValueError("CONTENT_PROVIDER currently supports only openai")
        if not self.settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is not configured")

        system_prompt = self.prompt if self.prompt is not None else _prompt_text()
        user_payload = {
            "scope": scope,
            "topic": clean_topic,
            "education_level": education_level,
            "language_mode": language_mode,
            "language_policy": policy.model_dump(),
            "evidence_sources": evidence,
            "output_contract": {
                "topic": "string",
                "education_level": "string",
                "language_mode": language_mode,
                "language_policy": policy.model_dump(),
                "estimated_duration_seconds": "positive integer: estimated from full narration, no duration target",
                "scenes": [{
                    "scene_number": "sequential integer starting at 1",
                    "title": "string",
                    "narration": "teacher-style Hindi/Hinglish voice-over; wrap any formula or equation in balanced <formula>...</formula> tags",
                    "on_screen_text": ["short slide text"],
                    "visual_description": "simple diagram or slide direction",
                    "duration_seconds": "positive integer estimated from narration; no duration limit",
                    "citation_ids": ["one or more exact source_id values from evidence_sources"],
                }],
                "citations": [{"source_id": "exact ID", "title": "exact title", "url": "exact URL", "publisher": "publisher"}],
                "revision_questions": [{"question": "string", "answer": "string", "explanation": "string"}],
            },
        }
        headers = {"Authorization": f"Bearer {self.settings.openai_api_key}", "Content-Type": "application/json"}
        request_body = {
            "model": self.settings.content_model,
            "temperature": 0.3,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
            ],
        }
        base_url = self.settings.openai_base_url.rstrip("/")
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(60.0, connect=10.0),
            transport=self.transport,
        ) as client:
            try:
                response = await client.post(f"{base_url}/chat/completions", headers=headers, json=request_body)
                response.raise_for_status()
                response_payload = response.json()
                raw_content = response_payload["choices"][0]["message"]["content"]
                if not isinstance(raw_content, str) or not raw_content.strip():
                    raise ValueError("Model returned an empty script")
                parsed = json.loads(raw_content)
            except (httpx.HTTPError, KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
                logger.exception("Teacher script generation request failed")
                raise RuntimeError("Teacher script generation failed; check provider response and configuration") from exc

        try:
            script = GeneratedScript.model_validate(parsed)
            if script.topic != clean_topic or script.education_level != education_level:
                raise ValueError("Generated topic or education level does not match the request")
            if script.language_policy != policy:
                raise ValueError("Generated language policy does not match the application policy")
            _validate_citations(script, evidence_ids)
            _validate_formula_tags(script)
        except (ValidationError, ValueError) as exc:
            logger.warning("Generated teacher script failed schema/evidence validation: %s", exc)
            raise ValueError(f"Generated script failed validation: {exc}") from exc

        citation_ids_used = {citation_id for scene in script.scenes for citation_id in scene.citation_ids}
        source_by_id = {item["source_id"]: item for item in evidence}
        if not citation_ids_used.issubset(source_by_id):
            raise ValueError("Generated script contains citations outside the retrieved evidence set")
        script_payload = script.model_dump()
        script_payload["citations"] = [
            {
                "source_id": source_id,
                "title": source_by_id[source_id]["title"],
                "url": source_by_id[source_id]["url"],
                "publisher": source_by_id[source_id]["publisher"],
            }
            for source_id in sorted(citation_ids_used)
        ]
        return script_payload
