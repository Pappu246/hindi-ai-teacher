from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.services.scope_context import ScopeContext


EducationLevel = Literal["class_6_8", "class_9_10", "class_11_12", "graduation"]
LanguageMode = Literal["hi-en", "hi", "hinglish"]


class TopicCreate(BaseModel):
    topic: str = Field(min_length=2, max_length=240)
    education_level: EducationLevel
    language_mode: LanguageMode = "hi-en"
    scope_context: ScopeContext = Field(default_factory=ScopeContext)

    @field_validator("topic")
    @classmethod
    def normalize_topic(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if len(normalized) < 2:
            raise ValueError("Topic must contain at least two non-whitespace characters")
        return normalized


class TopicCreated(BaseModel):
    id: UUID
    topic: str
    education_level: str
    language_mode: str
    status: str
    created_at: datetime


class TopicStatus(BaseModel):
    id: UUID
    topic: str
    education_level: str
    language_mode: str
    status: str
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime
    progress: dict[str, Any] = Field(default_factory=dict)
    topic_plan: dict[str, Any] | None = None
    coverage_report: dict[str, Any] | None = None
    citations: list[dict[str, str]] = Field(default_factory=list)
    duration_seconds: float | None = None


class VideoResult(BaseModel):
    id: UUID
    status: str
    video_url: str
    subtitles_path: str | None = None
    subtitles_url: str | None = None


class NotesResult(BaseModel):
    id: UUID
    status: str
    notes: str | None = None
    pdf_notes_url: str | None = None


class QuizResult(BaseModel):
    id: UUID
    status: str
    questions: list[dict[str, Any]] = Field(default_factory=list)


class TopicSummary(BaseModel):
    id: UUID
    topic: str
    education_level: str
    language_mode: str
    status: str
    created_at: datetime
    updated_at: datetime
    duration_seconds: float | None = None


class TopicList(BaseModel):
    topics: list[TopicSummary]
