from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl


EducationLevel = Literal["class_6_8", "class_9_10", "class_11_12", "graduation"]
LanguageMode = Literal["hi-en", "hi", "hinglish"]


class TopicCreate(BaseModel):
    topic: str = Field(min_length=2, max_length=240)
    education_level: EducationLevel
    language_mode: LanguageMode = "hi-en"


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


class VideoResult(BaseModel):
    id: UUID
    status: str
    video_url: str
    subtitles_path: str | None = None


class NotesResult(BaseModel):
    id: UUID
    status: str
    notes: str | None = None
    pdf_notes_url: str | None = None


class QuizResult(BaseModel):
    id: UUID
    status: str
    questions: list[dict[str, Any]] = Field(default_factory=list)
