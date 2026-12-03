import httpx
import pytest

from app.core.config import Settings
from app.services.research import (
    ResearchService,
    _canonical_url,
    _normalize_result,
    _search_serper,
    _search_tavily,
    _topic_relevance,
    build_search_queries,
    extract_relevant_content,
    is_trusted_source,
)


def test_build_search_queries_covers_core_angles_and_level() -> None:
    queries = build_search_queries("Photosynthesis", "class_9_10")
    assert len(queries) == 3
    assert all("Photosynthesis" in query for query in queries)
    assert any("secondary school" in query for query in queries)
    assert any("mechanism" in query for query in queries)


def test_build_search_queries_rejects_blank_topic() -> None:
    with pytest.raises(ValueError):
        build_search_queries("   ", "class_9_10")


def test_trusted_source_domains_are_prioritized() -> None:
    assert is_trusted_source("https://ncert.nic.in/textbook.php")
    assert is_trusted_source("https://www.nature.com/articles/example")
    assert is_trusted_source("https://dept.university.edu/course")
    assert not is_trusted_source("https://random-blog.example/post")


def test_canonical_url_removes_tracking_parameters() -> None:
    assert _canonical_url("https://Example.com/page/?utm_source=x&fbclid=abc&id=3#part") == "https://example.com/page?id=3"


def test_devanagari_topic_produces_relevance_terms() -> None:
    # A purely Hindi topic must still yield overlap-based relevance, not just
    # the provider score (regression for ASCII-only term extraction).
    topic = "सौर ऊर्जा"
    relevance = _topic_relevance(topic, "सौर ऊर्जा का महत्व", "सौर ऊर्जा का विवरण और उपयोग", 0.9)
    assert relevance > 0.5
    hindi_only = _topic_relevance(topic, topic, "सौर ऊर्जा का विवरण", 0.9)
    assert hindi_only > 0.5


def test_extract_relevant_content_strips_markup_and_normalizes_space() -> None:
    assert extract_relevant_content("<p>Solar <b>energy</b></p>\n  is clean") == "Solar energy is clean"


def test_normalize_result_extracts_citable_source_metadata() -> None:
    source = _normalize_result(
        {
            "title": "Photosynthesis - NCERT",
            "url": "https://ncert.nic.in/chapter",
            "content": "<p>Photosynthesis converts light energy into chemical energy.</p>",
            "score": 0.9,
        },
        "Photosynthesis",
        "tavily",
        "Photosynthesis",
    )
    assert source is not None
    assert source.title == "Photosynthesis - NCERT"
    assert source.publisher == "ncert.nic.in"
    assert source.trust_score == 1.0
    assert source.relevance_score > 0
    assert source.url == "https://ncert.nic.in/chapter"


def test_normalize_result_rejects_invalid_or_incomplete_sources() -> None:
    assert _normalize_result({"title": "No URL", "content": "Text"}, "q", "tavily", "topic") is None
    assert _normalize_result({"title": "Bad", "url": "javascript:alert(1)", "content": "Text"}, "q", "tavily", "topic") is None


@pytest.mark.asyncio
async def test_tavily_adapter_sends_search_request() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "api.tavily.com"
        assert request.read()
        return httpx.Response(200, json={"results": [{"title": "A", "url": "https://ncert.nic.in/a", "content": "Evidence"}]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        results = await _search_tavily(client, "photosynthesis", Settings(tavily_api_key="test-key"))
    assert results[0]["title"] == "A"


@pytest.mark.asyncio
async def test_serper_adapter_sends_search_request() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "google.serper.dev"
        assert request.headers["X-API-KEY"] == "test-key"
        return httpx.Response(200, json={"organic": [{"title": "A", "link": "https://ncert.nic.in/a", "snippet": "Evidence"}]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        results = await _search_serper(client, "photosynthesis", Settings(serper_api_key="test-key"))
    assert results[0]["link"] == "https://ncert.nic.in/a"


@pytest.mark.asyncio
async def test_research_service_ranks_trusted_results_first(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_tavily(client: httpx.AsyncClient, query: str, settings: Settings) -> list[dict[str, str]]:
        return [
            {"title": "Photosynthesis overview", "url": "https://blog.example/photosynthesis", "content": "Photosynthesis topic explanation", "score": 1},
            {"title": "Photosynthesis NCERT", "url": "https://ncert.nic.in/photosynthesis", "content": "Photosynthesis topic explanation", "score": 0.7},
        ]

    monkeypatch.setattr("app.services.research._search_tavily", fake_tavily)
    service = ResearchService(Settings(tavily_api_key="test-key", research_max_results=5))
    results = await service.search("Photosynthesis", "class_9_10")
    assert len(results) == 2
    assert results[0].url == "https://ncert.nic.in/photosynthesis"
    assert results[0].trust_score > results[1].trust_score
