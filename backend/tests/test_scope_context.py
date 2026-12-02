import pytest
from pydantic import ValidationError
from app.services.scope_context import ScopeContext, resolve_scope_context

def test_default_is_open_topic_without_a_syllabus():
    context = resolve_scope_context()
    assert context.mode == "open_topic"
    assert context.curriculum_text is None

def test_open_topic_accepts_any_subject_without_a_fixed_taxonomy():
    assert resolve_scope_context({"mode": "open_topic"}).mode == "open_topic"

def test_syllabus_alignment_requires_and_preserves_source_provenance():
    context = resolve_scope_context({
        "mode": "syllabus_aligned",
        "curriculum_text": "Unit 3 covers graph theory, trees, connectivity and graph coloring.",
        "curriculum_source_label": "Student-uploaded course syllabus",
        "curriculum_source_ref": "upload:syllabus-123",
    })
    assert context.mode == "syllabus_aligned"
    assert context.curriculum_source_ref == "upload:syllabus-123"

def test_syllabus_mode_without_curriculum_is_rejected():
    with pytest.raises(ValidationError):
        ScopeContext(mode="syllabus_aligned")

def test_curriculum_cannot_silently_change_open_topic_mode():
    with pytest.raises(ValidationError):
        ScopeContext(mode="open_topic", curriculum_text="Unit 3 covers graph theory, trees and graph coloring.",
                     curriculum_source_label="Uploaded syllabus")

def test_curriculum_source_label_is_required():
    with pytest.raises(ValidationError):
        ScopeContext(mode="syllabus_aligned",
                     curriculum_text="Unit 3 covers graph theory, trees and graph coloring.")

def test_short_curriculum_text_is_rejected():
    with pytest.raises(ValidationError):
        ScopeContext(mode="syllabus_aligned", curriculum_text="short",
                     curriculum_source_label="Uploaded syllabus")
