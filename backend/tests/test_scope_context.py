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

@pytest.mark.parametrize(
    "field,value",
    [("curriculum_source_label", "  "), ("curriculum_source_ref", "   ")],
)
def test_blank_curriculum_provenance_values_are_rejected(field, value):
    payload = {
        "mode": "syllabus_aligned",
        "curriculum_text": "Unit 3 covers graph theory, trees, connectivity and graph coloring.",
        "curriculum_source_label": "Uploaded syllabus",
        "curriculum_source_ref": "upload:unit-3",
    }
    payload[field] = value
    with pytest.raises(ValidationError):
        resolve_scope_context(payload)

def test_curriculum_provenance_is_trimmed():
    context = resolve_scope_context({
        "mode": "syllabus_aligned",
        "curriculum_text": "Unit 3 covers graph theory, trees, connectivity and graph coloring.",
        "curriculum_source_label": "  Uploaded syllabus  ",
        "curriculum_source_ref": "  upload:unit-3  ",
    })
    assert context.curriculum_source_label == "Uploaded syllabus"
    assert context.curriculum_source_ref == "upload:unit-3"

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


def test_resolve_scope_context_decodes_legacy_double_encoded_string():
    """A scope_context stored as a JSON string (double-encoded by the old
    write path) must be decoded before validation so persisted rows can
    still be recovered rather than landing in needs_review."""
    import json
    payload = {"mode": "syllabus_aligned",
               "curriculum_text": "Unit 3 covers graph theory.",
               "curriculum_source_label": "Test syllabus",
               "curriculum_source_ref": "test://unit-3"}
    context = resolve_scope_context(json.dumps(payload))
    assert context.mode == "syllabus_aligned"
    assert context.curriculum_source_ref == "test://unit-3"


def test_resolve_scope_context_rejects_non_json_string():
    with pytest.raises((ValueError, ValidationError)):
        resolve_scope_context("not json at all")


def test_topic_create_defaults_to_open_topic():
    from app.schemas.topics import TopicCreate
    payload = TopicCreate(topic='Photosynthesis', education_level='class_6_8')
    assert payload.scope_context.mode == 'open_topic'
    assert payload.scope_context.curriculum_text is None


def test_topic_create_accepts_syllabus_context():
    from app.schemas.topics import TopicCreate
    payload = TopicCreate(topic='Graph Theory', education_level='graduation', scope_context={
        'mode': 'syllabus_aligned',
        'curriculum_text': 'Unit 3 covers graph theory, trees, connectivity and graph coloring.',
        'curriculum_source_label': 'Uploaded syllabus',
        'curriculum_source_ref': 'upload:unit-3'})
    assert payload.scope_context.mode == 'syllabus_aligned'


def test_topic_create_rejects_missing_syllabus_text():
    from app.schemas.topics import TopicCreate
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        TopicCreate(topic='Graph Theory', education_level='graduation',
                    scope_context={'mode': 'syllabus_aligned'})


@pytest.mark.asyncio
async def test_pipeline_forwards_syllabus_context_and_separates_both_cache_keys():
    from uuid import uuid4
    from app.services.pipeline import Pipeline, NeedsReview
    from app.services.scope_review import ScopeReviewService

    class Store:
        def __init__(self):
            self.values = {}

        async def check_cancelled(self):
            return None

        async def get(self, key):
            return self.values.get(key)

        async def put(self, key, value):
            self.values[key] = value

        async def replace(self, key, value):
            self.values[key] = value

        async def progress(self, stage, details):
            return None

    plan = {
        "topic": "Binary Search",
        "education_level": "class_11_12",
        "scope": "Teach the core binary search learning scope.",
        "subtopics": [{
            "id": "overview",
            "title": "Binary Search overview",
            "research_queries": ["binary search overview"],
            "objectives": [{
                "id": "overview_objective",
                "kind": "concept",
                "description": "Explain how binary search halves a sorted search interval",
            }],
        }],
        "exclusions": [],
    }

    class Planner:
        def __init__(self):
            self.contexts = []

        async def plan(self, topic, level, *, scope_context=None):
            self.contexts.append(scope_context)
            return plan

    class Reviewer:
        VERSION = ScopeReviewService.VERSION

        def __init__(self):
            self.contexts = []

        def validate_plan(self, topic, level, value):
            return ScopeReviewService.validate_plan(topic, level, value)

        def validate_audit(self, topic, level, value, audit):
            return ScopeReviewService.validate_audit(topic, level, value, audit)

        async def review(self, topic, level, value, scope_context=None):
            self.contexts.append(scope_context)
            return {
                "topic": topic,
                "education_level": level,
                "plan_fingerprint": ScopeReviewService.fingerprint_plan(topic, level, value),
                "complete": True,
                "summary": "The test fixture represents its declared learning scope.",
                "expected_scope": [{
                    "title": "Binary Search overview",
                    "rationale": "Learners need the core sorted-data search mechanism.",
                    "covered_by_subtopic_id": "overview",
                    "covered_by_objective_ids": ["overview_objective"],
                }],
                "findings": [],
            }

    class NoResearch:
        async def search(self, query, level, *, queries=None):
            return []

    context_a = ScopeContext(
        mode="syllabus_aligned",
        curriculum_text="Unit 2 covers binary search concepts and its iterative search procedure.",
        curriculum_source_label="Test curriculum A",
        curriculum_source_ref="test://curriculum-a",
    ).model_dump()
    context_b = ScopeContext(
        mode="syllabus_aligned",
        curriculum_text="Unit 4 covers binary search complexity, worked examples and limitations.",
        curriculum_source_label="Test curriculum B",
        curriculum_source_ref="test://curriculum-b",
    ).model_dump()

    planner = Planner()
    reviewer = Reviewer()
    worker = Pipeline(
        Store(),
        coverage=planner,
        scope_review=reviewer,
        research=NoResearch(),
    )
    job_id = str(uuid4())

    for context in (context_a, context_b):
        with pytest.raises(NeedsReview, match="No trusted evidence"):
            await worker.run({
                "id": job_id,
                "topic": "Binary Search",
                "education_level": "class_11_12",
                "scope_context": context,
            })

    # Distinct curriculum contexts must reach both models and must not reuse
    # a plan or adversarial audit cached for a different curriculum.
    assert planner.contexts == [context_a, context_b]
    assert reviewer.contexts == [context_a, context_b]

@pytest.mark.asyncio
@pytest.mark.parametrize(
    "scope_context",
    [
        {
            "mode": "syllabus_aligned",
            "curriculum_text": "short",
            "curriculum_source_label": "Untrusted test input",
        },
        '{"mode":',
    ],
)
async def test_invalid_persisted_scope_context_blocks_before_planning(scope_context):
    from app.services.pipeline import Pipeline, NeedsReview

    class Store:
        def __init__(self):
            self.events = []

        async def progress(self, stage, details):
            self.events.append((stage, details))

    class Planner:
        def __init__(self):
            self.calls = 0

        async def plan(self, topic, level, *, scope_context=None):
            self.calls += 1
            raise AssertionError("planner must not receive invalid persisted context")

    class Research:
        def __init__(self):
            self.calls = 0

        async def search(self, query, level, *, queries=None):
            self.calls += 1
            return []

    store, planner, research = Store(), Planner(), Research()
    worker = Pipeline(store, coverage=planner, research=research)

    with pytest.raises(NeedsReview, match="Invalid topic scope context"):
        await worker.run({
            "id": "invalid-scope-context",
            "topic": "Graph Theory",
            "education_level": "graduation",
            "scope_context": scope_context,
        })

    assert planner.calls == 0
    assert research.calls == 0
    assert any(
        stage == "needs_review"
        and details.get("scope_gate") == "blocked"
        and "scope_context_error" in details
        for stage, details in store.events
    )

@pytest.mark.asyncio
async def test_invalid_generated_scope_plan_is_recorded_as_needs_review_before_research():
    from uuid import uuid4

    from app.services.pipeline import NeedsReview, Pipeline

    class Store:
        def __init__(self):
            self.events = []

        async def check_cancelled(self):
            return None

        async def get(self, key):
            return None

        async def put(self, key, value):
            raise AssertionError("An invalid plan must not be cached")

        async def progress(self, stage, details):
            self.events.append((stage, details))

    class InvalidPlanner:
        def __init__(self):
            self.calls = 0

        async def plan(self, topic, level, *, scope_context=None):
            self.calls += 1
            raise ValueError("Planner returned a mismatched topic")

    class Research:
        def __init__(self):
            self.calls = 0

        async def search(self, query, level, *, queries=None):
            self.calls += 1
            return []

    store, planner, research = Store(), InvalidPlanner(), Research()
    worker = Pipeline(store, coverage=planner, research=research)

    with pytest.raises(NeedsReview, match="Topic scope planning failed"):
        await worker.run({
            "id": str(uuid4()),
            "topic": "Graph Theory",
            "education_level": "graduation",
        })

    assert planner.calls == 1
    assert research.calls == 0
    assert any(
        stage == "needs_review"
        and details.get("scope_gate") == "blocked"
        and "scope_plan_error" in details
        for stage, details in store.events
    )


@pytest.mark.asyncio
async def test_create_topic_persists_scope_context_as_jsonb(monkeypatch):
    import json
    import sys
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from uuid import uuid4

    from app.api.routes import topics as topic_routes
    from app.schemas.topics import TopicCreate

    context = {
        "mode": "syllabus_aligned",
        "curriculum_text": "Unit 3 covers graph theory, trees and graph coloring.",
        "curriculum_source_label": "Test syllabus",
        "curriculum_source_ref": "test://unit-3",
    }
    payload = TopicCreate(
        topic="Graph Theory",
        education_level="graduation",
        scope_context=context,
    )
    job_id = uuid4()

    class _Tx:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

    class Pool:
        query = ""
        args = ()

        def acquire(self):
            return self

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        def transaction(self):
            return _Tx()

        async def fetchval(self, query, *args):
            if "pg_advisory_xact_lock" in query:
                return True
            if "status = ANY" in query or "created_at >=" in query:
                return 0
            raise AssertionError(f"Unexpected fetchval: {query}")

        async def fetchrow(self, query, *args):
            self.query, self.args = query, args
            return {
                "id": job_id,
                "topic": payload.topic,
                "education_level": payload.education_level,
                "language_mode": payload.language_mode,
                "status": "queued",
                "created_at": datetime.now(timezone.utc),
            }

    async def no_thread(function, *args, **kwargs):
        return None

    monkeypatch.setattr(topic_routes.asyncio, "to_thread", no_thread)
    monkeypatch.setitem(
        sys.modules,
        "app.tasks.pipeline",
        SimpleNamespace(generate_topic=SimpleNamespace(delay=lambda *_: None)),
    )
    pool = Pool()

    await topic_routes.create_topic(payload, {"id": "test-user"}, pool)

    assert "scope_context" in pool.query
    assert "$5::jsonb" in pool.query
    assert pool.args[4] == payload.scope_context.model_dump()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure,expected_exception",
    [
        ("timeout", "transport"),
        ("rate_limit", "status"),
        ("server_error", "status"),
    ],
)
async def test_scope_reviewer_preserves_retryable_provider_failures(failure, expected_exception):
    import httpx

    from app.core.config import Settings
    from app.services.fact_checking import FactCheckingService
    from app.services.scope_review import ScopeReviewService

    plan = {
        "topic": "Graph Theory",
        "education_level": "graduation",
        "scope": "Teach core graph theory concepts and representations.",
        "subtopics": [{
            "id": "graphs",
            "title": "Graph representations",
            "research_queries": ["graph representations adjacency matrix list"],
            "objectives": [{
                "id": "representations",
                "kind": "concept",
                "description": "Represent graphs using adjacency lists and matrices",
            }],
        }],
        "exclusions": [],
    }

    def fail(request):
        if failure == "timeout":
            raise httpx.ReadTimeout("temporary provider timeout", request=request)
        status = 429 if failure == "rate_limit" else 503
        return httpx.Response(status, request=request)

    settings = Settings(
        content_provider="openai",
        openai_api_key="test-only-not-a-real-key",
        openai_base_url="https://mock-provider.invalid/v1",
        content_model="test-model",
    )
    model = FactCheckingService(settings=settings, transport=httpx.MockTransport(fail))
    reviewer = ScopeReviewService(model=model)

    expected = httpx.TransportError if expected_exception == "transport" else httpx.HTTPStatusError
    with pytest.raises(expected):
        await reviewer.review("Graph Theory", "graduation", plan)


@pytest.mark.asyncio
async def test_scope_reviewer_keeps_permanent_provider_http_errors_fail_closed():
    import httpx

    from app.core.config import Settings
    from app.services.fact_checking import FactCheckingService
    from app.services.scope_review import ScopeReviewService, ScopeValidationError

    plan = {
        "topic": "Graph Theory",
        "education_level": "graduation",
        "scope": "Teach core graph theory concepts and representations.",
        "subtopics": [{
            "id": "graphs",
            "title": "Graph representations",
            "research_queries": ["graph representations adjacency matrix list"],
            "objectives": [{
                "id": "representations",
                "kind": "concept",
                "description": "Represent graphs using adjacency lists and matrices",
            }],
        }],
        "exclusions": [],
    }

    def fail(request):
        return httpx.Response(400, request=request)

    settings = Settings(
        content_provider="openai",
        openai_api_key="test-only-not-a-real-key",
        openai_base_url="https://mock-provider.invalid/v1",
        content_model="test-model",
    )
    model = FactCheckingService(settings=settings, transport=httpx.MockTransport(fail))
    reviewer = ScopeReviewService(model=model)

    with pytest.raises(ScopeValidationError, match="manual review"):
        await reviewer.review("Graph Theory", "graduation", plan)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure,status",
    [("timeout", None), ("http_status", 429), ("http_status", 503)],
)
async def test_pipeline_propagates_retryable_scope_provider_failures(failure, status):
    import httpx
    from uuid import uuid4

    from app.services.pipeline import Pipeline
    from app.services.scope_review import ScopeReviewService

    plan = {
        "topic": "Graph Theory",
        "education_level": "graduation",
        "scope": "Teach core graph theory concepts and representations.",
        "subtopics": [{
            "id": "graphs",
            "title": "Graph representations",
            "research_queries": ["graph representations adjacency matrix list"],
            "objectives": [{
                "id": "representations",
                "kind": "concept",
                "description": "Represent graphs using adjacency lists and matrices",
            }],
        }],
        "exclusions": [],
    }

    request = httpx.Request("POST", "https://mock-provider.invalid/v1/chat/completions")
    if failure == "timeout":
        provider_error = httpx.ReadTimeout("temporary provider timeout", request=request)
    else:
        response = httpx.Response(status, request=request)
        provider_error = httpx.HTTPStatusError(
            f"temporary provider HTTP {status}", request=request, response=response
        )

    class Store:
        def __init__(self):
            self.values = {}
            self.events = []

        async def check_cancelled(self):
            return None

        async def get(self, key):
            return self.values.get(key)

        async def put(self, key, value):
            self.values[key] = value

        async def replace(self, key, value):
            self.values[key] = value

        async def progress(self, stage, details):
            self.events.append((stage, details))

    class Planner:
        async def plan(self, topic, level, *, scope_context=None):
            return plan

    class Reviewer:
        VERSION = ScopeReviewService.VERSION

        def validate_plan(self, topic, level, value):
            return ScopeReviewService.validate_plan(topic, level, value)

        def validate_audit(self, topic, level, value, audit):
            return ScopeReviewService.validate_audit(topic, level, value, audit)

        async def review(self, topic, level, value, scope_context=None):
            raise provider_error

    class Research:
        def __init__(self):
            self.calls = 0

        async def search(self, query, level, *, queries=None):
            self.calls += 1
            return []

    store, research = Store(), Research()
    worker = Pipeline(
        store,
        coverage=Planner(),
        scope_review=Reviewer(),
        research=research,
    )

    with pytest.raises(type(provider_error)) as caught:
        await worker.run({
            "id": str(uuid4()),
            "topic": "Graph Theory",
            "education_level": "graduation",
        })

    assert caught.value is provider_error
    assert research.calls == 0
    assert not any(stage == "needs_review" for stage, _ in store.events)
