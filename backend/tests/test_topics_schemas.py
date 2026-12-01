import pytest
from pydantic import ValidationError

from app.schemas.topics import TopicCreate


def test_topic_payload_accepts_supported_level() -> None:
    payload = TopicCreate(topic="  Photosynthesis  ", education_level="class_9_10")
    assert payload.topic == "Photosynthesis"
    assert payload.language_mode == "hi-en"


@pytest.mark.parametrize("topic", ["", "x", "  ", "a" * 241])
def test_topic_payload_rejects_invalid_topic_length(topic: str) -> None:
    with pytest.raises(ValidationError):
        TopicCreate(topic=topic, education_level="class_9_10")


def test_topic_payload_rejects_unknown_education_level() -> None:
    with pytest.raises(ValidationError):
        TopicCreate(topic="Photosynthesis", education_level="college")
