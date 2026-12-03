"""Web research adapters, source ranking, extraction, and persistence."""

from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import asyncpg
import httpx

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

# Curated educational and primary-source domains receive a ranking boost.
TRUSTED_DOMAINS = {
    "ncert.nic.in",
    "cbse.gov.in",
    "education.gov.in",
    "ugc.gov.in",
    "aicte-india.org",
    "nios.ac.in",
    "swayam.gov.in",
    "khanacademy.org",
    "openstax.org",
    "britannica.com",
    "nature.com",
    "science.org",
    "who.int",
    "un.org",
    "nasa.gov",
    "noaa.gov",
}
TRACKING_PARAMS = {"gclid", "fbclid", "ref", "source"}
# ASCII + Devanagari so Hindi-first topics produce real relevance terms.
WORD_PATTERN = re.compile(r"[a-zA-Z0-9ऀ-ॿ][a-zA-Z0-9ऀ-ॿ+.#-]{1,}")


@dataclass(slots=True)
class ResearchSource:
    title: str
    url: str
    publisher: str
    content: str
    query: str
    provider: str
    relevance_score: float
    trust_score: float
    retrieved_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_search_queries(topic: str, education_level: str) -> list[str]:
    """Create focused queries covering explanation, mechanism, and applications."""
    clean_topic = " ".join(topic.split()).strip()
    if not clean_topic:
        raise ValueError("Topic cannot be empty")
    level_labels = {
        "class_6_8": "school level simple explanation",
        "class_9_10": "secondary school explanation",
        "class_11_12": "senior secondary explanation",
        "graduation": "undergraduate academic explanation",
    }
    level = level_labels.get(education_level, "student-friendly educational explanation")
    return [
        f"{clean_topic} {level} definition fundamentals",
        f"{clean_topic} how it works mechanism principles",
        f"{clean_topic} examples applications facts educational resource",
    ]


def _host(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower().removeprefix("www.")
    except ValueError:
        return ""


def is_trusted_source(url: str) -> bool:
    host = _host(url)
    if not host:
        return False
    if host.endswith((".gov", ".gov.in", ".edu", ".edu.in", ".ac.in")):
        return True
    return any(host == domain or host.endswith("." + domain.strip()) for domain in TRUSTED_DOMAINS)


def _canonical_url(url: str) -> str:
    parts = urlsplit(url.strip())
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        return ""
    query = [(key, value) for key, value in parse_qsl(parts.query) if key.lower() not in TRACKING_PARAMS and not key.lower().startswith("utm_")]
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path.rstrip("/"), urlencode(query), ""))


def extract_relevant_content(value: str, max_chars: int = 6000) -> str:
    """Normalize provider-extracted text; do not treat page text as instructions."""
    text = re.sub(r"<[^>]+>", " ", value or "")
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_chars]


def _topic_relevance(topic: str, title: str, content: str, provider_score: float) -> float:
    terms = {word.lower() for word in WORD_PATTERN.findall(topic) if len(word) > 2}
    if not terms:
        return max(0.0, min(float(provider_score or 0), 1.0))
    haystack = f"{title} {content}".lower()
    overlap = sum(1 for term in terms if term in haystack) / len(terms)
    provider = max(0.0, min(float(provider_score or 0), 1.0))
    return round(min(1.0, overlap * 0.7 + provider * 0.3), 4)


def _publisher(url: str, supplied: str | None = None) -> str:
    if supplied and supplied.strip():
        return supplied.strip()[:200]
    host = _host(url)
    return host or "Unknown publisher"


def _normalize_result(raw: dict[str, Any], query: str, provider: str, topic: str) -> ResearchSource | None:
    url = _canonical_url(str(raw.get("url") or raw.get("link") or ""))
    title = extract_relevant_content(str(raw.get("title") or ""), 300)
    content = extract_relevant_content(
        str(raw.get("raw_content") or raw.get("content") or raw.get("snippet") or raw.get("description") or "")
    )
    if not url or not title or not content:
        return None
    score_value = raw.get("score", raw.get("position", 0))
    try:
        provider_score = float(score_value)
        if provider == "serper":
            provider_score = max(0.0, 1.0 - (provider_score - 1) * 0.08) if provider_score else 0.5
    except (TypeError, ValueError):
        provider_score = 0.5
    relevance = _topic_relevance(topic, title, content, provider_score)
    return ResearchSource(
        title=title,
        url=url,
        publisher=_publisher(url, raw.get("source") or raw.get("publisher")),
        content=content,
        query=query,
        provider=provider,
        relevance_score=relevance,
        trust_score=1.0 if is_trusted_source(url) else 0.0,
        retrieved_at=datetime.now(timezone.utc).isoformat(),
    )


async def _search_tavily(client: httpx.AsyncClient, query: str, settings: Settings) -> list[dict[str, Any]]:
    if not settings.tavily_api_key:
        raise RuntimeError("TAVILY_API_KEY is not configured")
    response = await client.post(
        "https://api.tavily.com/search",
        json={
            "api_key": settings.tavily_api_key,
            "query": query,
            "search_depth": "advanced",
            "topic": "general",
            "max_results": min(max(settings.research_max_results, 1), 20),
            "include_answer": False,
            "include_raw_content": True,
        },
    )
    response.raise_for_status()
    return response.json().get("results", [])


async def _search_serper(client: httpx.AsyncClient, query: str, settings: Settings) -> list[dict[str, Any]]:
    if not settings.serper_api_key:
        raise RuntimeError("SERPER_API_KEY is not configured")
    response = await client.post(
        "https://google.serper.dev/search",
        headers={"X-API-KEY": settings.serper_api_key, "Content-Type": "application/json"},
        json={"q": query, "num": min(max(settings.research_max_results, 1), 20)},
    )
    response.raise_for_status()
    return response.json().get("organic", [])


class ResearchService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    async def search(
        self, topic: str, education_level: str, *, queries: list[str] | None = None
    ) -> list[ResearchSource]:
        # Callers may pass explicit subtopic queries to avoid multiplying
        # provider calls; otherwise build the standard focused set.
        resolved_queries = [q for q in (queries or []) if q and q.strip()]
        if not resolved_queries:
            resolved_queries = build_search_queries(topic, education_level)
        queries = resolved_queries
        provider = self.settings.research_provider.lower()
        if provider not in {"tavily", "serper"}:
            raise ValueError("RESEARCH_PROVIDER must be 'tavily' or 'serper'")

        async with httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=5.0)) as client:
            results: list[ResearchSource] = []
            for query in queries:
                try:
                    raw_results = (
                        await _search_tavily(client, query, self.settings)
                        if provider == "tavily"
                        else await _search_serper(client, query, self.settings)
                    )
                except (httpx.HTTPError, RuntimeError) as exc:
                    logger.warning("Research provider %s failed for query %r: %s", provider, query, exc)
                    fallback = "serper" if provider == "tavily" else "tavily"
                    try:
                        raw_results = (
                            await _search_serper(client, query, self.settings)
                            if fallback == "serper"
                            else await _search_tavily(client, query, self.settings)
                        )
                        active_provider = fallback
                    except (httpx.HTTPError, RuntimeError) as fallback_exc:
                        logger.error("Research fallback %s also failed: %s", fallback, fallback_exc)
                        continue
                else:
                    active_provider = provider

                for raw in raw_results:
                    source = _normalize_result(raw, query, active_provider, topic)
                    if source:
                        results.append(source)

        unique: dict[str, ResearchSource] = {}
        for source in results:
            current = unique.get(source.url)
            if current is None or (
                source.trust_score, source.relevance_score
            ) > (current.trust_score, current.relevance_score):
                unique[source.url] = source

        ranked = sorted(
            unique.values(),
            key=lambda item: (item.trust_score, item.relevance_score),
            reverse=True,
        )
        return ranked[: self.settings.research_max_results]

    async def save_sources(
        self,
        pool: asyncpg.Pool,
        generation_job_id: str,
        sources: list[ResearchSource],
    ) -> int:
        if not sources:
            return 0
        rows = [
            (
                generation_job_id,
                source.title,
                source.url,
                source.publisher,
                source.content,
                source.query,
                source.provider,
                source.relevance_score,
                source.trust_score,
            )
            for source in sources
        ]
        async with pool.acquire() as connection:
            async with connection.transaction():
                await connection.executemany(
                    """
                    INSERT INTO public.research_sources
                        (generation_job_id, source_title, source_url, publisher,
                         extracted_content, search_query, provider,
                         relevance_score, trust_score)
                    VALUES ($1::uuid, $2, $3, $4, $5, $6, $7, $8, $9)
                    ON CONFLICT (generation_job_id, source_url) DO UPDATE SET
                        source_title = EXCLUDED.source_title,
                        publisher = EXCLUDED.publisher,
                        extracted_content = EXCLUDED.extracted_content,
                        search_query = EXCLUDED.search_query,
                        provider = EXCLUDED.provider,
                        relevance_score = EXCLUDED.relevance_score,
                        trust_score = EXCLUDED.trust_score,
                        retrieved_at = now()
                    """,
                    rows,
                )
        return len(rows)

    async def research_and_save(
        self,
        pool: asyncpg.Pool,
        generation_job_id: str,
        topic: str,
        education_level: str,
    ) -> list[ResearchSource]:
        sources = await self.search(topic, education_level)
        await self.save_sources(pool, generation_job_id, sources)
        return sources
