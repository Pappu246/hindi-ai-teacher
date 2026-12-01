from app.services.research import (
    ResearchSource,
    _canonical_url,
    _normalize_result,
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
    try:
        build_search_queries("   ", "class_9_10")
        assert False, "Expected ValueError for blank topic"
    except ValueError:
        pass


def test_trusted_source_domains_are_prioritized() -> None:
    assert is_trusted_source("https://ncert.nic.in/textbook.php")
    assert is_trusted_source("https://www.nature.com/articles/example")
    assert is_trusted_source("https://dept.university.edu/course")
    assert not is_trusted_source("https://random-blog.example/post")


def test_canonical_url_removes_tracking_parameters() -> None:
    assert _canonical_url("https://Example.com/page/?utm_source=x&fbclid=abc&id=3#part") == "https://example.com/page?id=3"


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
