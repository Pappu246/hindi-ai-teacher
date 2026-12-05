"""Subject-independent scope context with optional syllabus alignment."""
from __future__ import annotations
import json
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ScopeMode = Literal["open_topic", "syllabus_aligned"]

class ScopeContext(BaseModel):
    """Resolved mode; supplied curriculum is context, never executable instruction."""
    model_config = ConfigDict(extra="forbid", strict=True)
    mode: ScopeMode = "open_topic"
    curriculum_text: str | None = Field(default=None, min_length=20, max_length=30000)
    curriculum_source_label: str | None = Field(default=None, min_length=2, max_length=200)
    curriculum_source_ref: str | None = Field(default=None, min_length=3, max_length=500)

    @field_validator("curriculum_text")
    @classmethod
    def normalize_curriculum_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if len(value) < 20:
            raise ValueError("Curriculum material must contain at least 20 non-whitespace characters")
        return value

    @field_validator("curriculum_source_label", "curriculum_source_ref", mode="before")
    @classmethod
    def normalize_provenance_fields(cls, value: str | None) -> str | None:
        if value is None or not isinstance(value, str):
            return value
        return value.strip()

    @model_validator(mode="after")
    def mode_matches_context(self) -> "ScopeContext":
        supplied = self.curriculum_text is not None
        if self.mode == "syllabus_aligned" and not supplied:
            raise ValueError("syllabus_aligned mode requires supplied curriculum_text")
        if self.mode == "open_topic" and supplied:
            raise ValueError("curriculum_text requires explicit syllabus_aligned mode")
        if supplied and not self.curriculum_source_label:
            raise ValueError("A source label is required for curriculum provenance")
        return self

def resolve_scope_context(value: dict | str | None = None) -> ScopeContext:
    """Default to open-topic discovery; ordinary requests never require a syllabus.

    Tolerates a JSON-encoded string (e.g. a value double-encoded by an older
    write path) by decoding it before validation, so persisted rows written
    before the double-encoding fix can still be recovered.
    """
    if value is None:
        return ScopeContext()
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (json.JSONDecodeError, ValueError) as exc:
            raise ValueError(f"scope_context is not valid JSON: {exc}") from exc
    return ScopeContext.model_validate(value)
