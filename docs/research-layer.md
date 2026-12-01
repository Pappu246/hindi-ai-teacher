# Web Research Layer

## Flow

```text
Topic + education level
        |
        v
build_search_queries (fundamentals / mechanism / applications)
        |
        v
Tavily (configured primary) ---- on provider failure ----> Serper fallback
        |
        v
Normalize title, URL, publisher, extracted text
        |
        v
Canonical URL + deduplicate
        |
        v
Trust score + topic relevance score
        |
        v
Rank trusted sources first
        |
        v
research_sources (PostgreSQL)
        |
        v
Fact-checking layer maps individual claims to evidence
```

## Provider configuration

Set `RESEARCH_PROVIDER=tavily` or `RESEARCH_PROVIDER=serper`. Add the corresponding API key. If the configured provider fails and the other provider key exists, the service tries that provider for the affected query.

Tavily returns extracted result content. Serper returns search-result snippets; the service stores those snippets as evidence excerpts and does not claim that it has crawled the full source page.

## Query strategy

Three focused queries are generated for each topic:
1. Definition and fundamentals at the selected education level.
2. How the topic works, its mechanism, and principles.
3. Examples, applications, and educational facts.

## Ranking

Government, education, university, and curated academic/reference domains receive a trust score of 1.0. Other domains receive 0.0. Results are sorted by trust score first and topic relevance second. This is a prioritization heuristic, not proof that a source is correct; fact-checking must still verify each claim.

## Persistence

`ResearchService.research_and_save(pool, generation_job_id, topic, education_level)` searches and upserts source records into `public.research_sources`. The table stores the exact URL, title, publisher, provider, query, extracted text, trust/relevance scores, and retrieval timestamp. Duplicate URLs for the same generation job are updated instead of duplicated.

Apply `supabase/migrations/0002_research_sources.sql` after the initial schema migration. RLS allows authenticated users to read only sources belonging to their own generation jobs.

The existing `source_citations` table is reserved for claim-level verification records. The research stage deliberately does not fabricate a claim just to populate its required `claim_text` field.

## Current boundary

This is a service module intended to be called by the Celery generation worker. The existing `POST /api/topics` endpoint still only creates a queued job; it does not yet invoke the research service or enqueue a worker task. That integration is the next pipeline step.
