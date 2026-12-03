"""Claim extraction, evidence verification, and conservative script filtering."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Literal, Mapping, Sequence
from uuid import UUID

import asyncpg
import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.core.config import Settings, get_settings
from app.services.arithmetic import numeric_equality_issue, symbolic_formula_issue
from app.services.evidence_conflict import cross_source_conflict
from app.services.numeric_entailment import numeric_claim_disagreement

logger = logging.getLogger(__name__)

ClaimStatus = Literal["Supported", "Unsupported", "Needs More Evidence"]


class ExtractedClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")
    claim_id: str = Field(min_length=1, max_length=40)
    scene_number: int = Field(ge=1)
    exact_text: str = Field(min_length=3, max_length=1200)


class ClaimExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    claims: list[ExtractedClaim] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_unique_claim_ids(self) -> "ClaimExtraction":
        ids = [claim.claim_id for claim in self.claims]
        if len(ids) != len(set(ids)):
            raise ValueError("Claim IDs must be unique")
        return self


class CitationAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_id: str
    supports_claim: bool
    evidence_excerpt: str = Field(default="", max_length=1200)


class ClaimVerdict(BaseModel):
    model_config = ConfigDict(extra="forbid")
    claim_id: str
    status: ClaimStatus
    reason: str = Field(min_length=3, max_length=1200)
    citation_assessments: list[CitationAssessment] = Field(default_factory=list, max_length=12)


class VerificationBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    verdicts: list[ClaimVerdict] = Field(default_factory=list)


class FactCheckResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["passed", "passed_with_removals", "needs_review"]
    original_claim_count: int
    supported_claim_count: int
    unsupported_claim_count: int
    needs_more_evidence_count: int
    removed_claim_count: int
    citation_accuracy: bool
    citation_issues: list[str]
    claims: list[dict[str, Any]]
    script: dict[str, Any]


def _load_prompt(filename: str) -> str:
    path = Path(__file__).resolve().parents[2] / "prompts" / filename
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        logger.exception("Unable to load fact-check prompt: %s", path)
        raise RuntimeError(f"Fact-check prompt {filename} is unavailable") from exc


def _normalize_sources(sources: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, str]]:
    normalized: dict[str, dict[str, str]] = {}
    for source in sources:
        source_id = str(source.get("source_id") or source.get("id") or "").strip()
        title = str(source.get("title") or source.get("source_title") or "").strip()
        url = str(source.get("url") or source.get("source_url") or "").strip()
        content = str(source.get("content") or source.get("extracted_content") or "").strip()
        publisher = str(source.get("publisher") or "").strip()
        if source_id and title and url and content:
            normalized[source_id] = {
                "source_id": source_id,
                "title": title[:300],
                "url": url[:2000],
                "publisher": publisher[:200],
                "evidence": content,
            }
    if not normalized:
        raise ValueError("Fact-checking requires complete retrieved source records")
    return normalized


def _script_scenes(script: Mapping[str, Any]) -> list[dict[str, Any]]:
    scenes = script.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise ValueError("Script must contain a non-empty scenes array")
    normalized: list[dict[str, Any]] = []
    for scene in scenes:
        if not isinstance(scene, Mapping) or not isinstance(scene.get("narration"), str):
            raise ValueError("Every script scene must contain narration text")
        normalized.append(dict(scene))
    return normalized


def _extract_json_content(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        content = payload["choices"][0]["message"]["content"]
        if not isinstance(content, str) or not content.strip():
            raise ValueError("Model returned empty JSON content")
        value = json.loads(content)
        if not isinstance(value, dict):
            raise ValueError("Model response must be a JSON object")
        return value
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise RuntimeError("Fact-check model returned an invalid response") from exc


def _apply_verdicts(
    script: Mapping[str, Any],
    extracted: list[ExtractedClaim],
    verdicts: list[ClaimVerdict],
    sources: dict[str, dict[str, str]],
) -> FactCheckResult:
    scene_list = _script_scenes(script)
    scenes_by_number = {int(scene.get("scene_number", index + 1)): scene for index, scene in enumerate(scene_list)}
    claim_by_id = {claim.claim_id: claim for claim in extracted}
    verdict_by_id = {verdict.claim_id: verdict for verdict in verdicts}
    issues: list[str] = []
    report: list[dict[str, Any]] = []
    supported_count = unsupported_count = needs_count = removed_count = 0
    citation_ids_used: set[str] = set()

    duplicate_verdict_ids = {
        verdict.claim_id
        for verdict in verdicts
        if sum(1 for item in verdicts if item.claim_id == verdict.claim_id) > 1
    }
    if duplicate_verdict_ids:
        issues.append("Duplicate claim verdict IDs returned by verifier")
    for claim in extracted:
        scene = scenes_by_number.get(claim.scene_number)
        if scene is None or claim.exact_text not in str(scene.get("narration", "")):
            issues.append(f"{claim.claim_id}: extracted claim text is not an exact substring of its source scene")
            verdict = verdict_by_id.get(claim.claim_id)
            status: ClaimStatus = "Needs More Evidence"
            reason = "Claim-to-script alignment failed; scene cannot be safely retained."
            assessments: list[CitationAssessment] = []
        elif claim.claim_id in duplicate_verdict_ids:
            status = "Needs More Evidence"
            reason = "Multiple conflicting verdict records were returned for this claim."
            assessments = []
        else:
            verdict = verdict_by_id.get(claim.claim_id)
            if verdict is None:
                status = "Needs More Evidence"
                reason = "No verification verdict was returned for this claim."
                assessments = []
            else:
                status = verdict.status
                reason = verdict.reason
                assessments = verdict.citation_assessments

        valid_supporting_ids: list[str] = []
        for assessment in assessments:
            if assessment.source_id not in sources:
                issues.append(f"{claim.claim_id}: unknown citation ID {assessment.source_id}")
                continue
            if assessment.supports_claim and assessment.evidence_excerpt.strip():
                if assessment.evidence_excerpt not in sources[assessment.source_id]["evidence"]:
                    issues.append(
                        f"{claim.claim_id}: citation {assessment.source_id} excerpt is not present in retrieved source text"
                    )
                    continue
                valid_supporting_ids.append(assessment.source_id)
            elif assessment.supports_claim:
                issues.append(f"{claim.claim_id}: citation {assessment.source_id} lacks a supporting evidence excerpt")

        assessment_ids = [item.source_id for item in assessments]
        if len(assessment_ids) != len(set(assessment_ids)):
            issues.append(f"{claim.claim_id}: duplicate source assessments returned by verifier")
            status = "Needs More Evidence"
            reason = "Conflicting or duplicate source assessments require independent review."
        if status == "Supported" and not valid_supporting_ids:
            status = "Needs More Evidence"
            reason = "Verifier did not provide a valid source-specific supporting excerpt."
        arithmetic_issue = numeric_equality_issue(claim.exact_text)
        if status == "Supported" and arithmetic_issue:
            status = "Needs More Evidence"
            reason = arithmetic_issue
        # A tagged symbolic/unit formula the arithmetic guard cannot verify must
        # not pass as auto-supported; it needs independent mathematical review.
        if status == "Supported":
            symbolic_issue = symbolic_formula_issue(claim.exact_text)
            if symbolic_issue:
                status = "Needs More Evidence"
                reason = symbolic_issue
                issues.append(f"{claim.claim_id}: {symbolic_issue}")
        # A Supported claim stating a specific quantity must have that value
        # present in a supporting excerpt; absence is a negative finding even
        # when the model verdict says Supported (bounded, not full entailment).
        if status == "Supported" and valid_supporting_ids:
            excerpt_texts = [sources[sid]["evidence"] for sid in valid_supporting_ids]
            numeric_issue = numeric_claim_disagreement(claim.exact_text, excerpt_texts)
            if numeric_issue:
                status = "Needs More Evidence"
                reason = numeric_issue
                issues.append(f"{claim.claim_id}: {numeric_issue}")
        # A source explicitly recorded as not supporting the claim, with a
        # verbatim excerpt, is disputed evidence and can never stay Supported.
        disputed_ids = [
            item.source_id
            for item in assessments
            if not item.supports_claim
            and item.source_id in sources
            and item.evidence_excerpt.strip()
            and item.evidence_excerpt in sources[item.source_id]["evidence"]
        ]
        if status == "Supported" and disputed_ids:
            status = "Needs More Evidence"
            reason = (
                "Disputed evidence: sources "
                + ", ".join(sorted(set(disputed_ids)))
                + " contain verbatim evidence recorded against this claim."
            )
            issues.append(f"{claim.claim_id}: source evidence disputes the claim")
        # Two valid supporting excerpts that contradict each other mean the
        # evidence base itself is disputed; the claim may not be published.
        if status == "Supported" and len(valid_supporting_ids) >= 2:
            excerpt_by_source = {
                item.source_id: item.evidence_excerpt
                for item in assessments
                if item.supports_claim
            }
            conflict_issue = cross_source_conflict(
                [excerpt_by_source[source_id] for source_id in valid_supporting_ids]
            )
            if conflict_issue:
                status = "Needs More Evidence"
                reason = (
                    "Conflicting supporting evidence from sources "
                    + ", ".join(valid_supporting_ids)
                    + ": "
                    + conflict_issue
                    + "."
                )
                issues.append(f"{claim.claim_id}: {conflict_issue}")
        if status == "Supported":
            supported_count += 1
            citation_ids_used.update(valid_supporting_ids)
        elif status == "Unsupported":
            unsupported_count += 1
            removed_count += 1
        else:
            needs_count += 1
            removed_count += 1

        report.append({
            "claim_id": claim.claim_id,
            "scene_number": claim.scene_number,
            "claim_text": claim.exact_text,
            "status": status,
            "reason": reason,
            "citation_ids": valid_supporting_ids if status == "Supported" else [],
            "citation_assessments": [item.model_dump() for item in assessments],
        })

    # Missing verdicts are treated as unverified, never implicitly supported.
    for unknown_claim_id in set(verdict_by_id) - set(claim_by_id):
        issues.append(f"Verifier returned unknown claim ID {unknown_claim_id}")
    if set(verdict_by_id) != set(claim_by_id):
        issues.append("Verifier verdict set does not exactly match extracted claim set")

    # Remove every non-supported factual claim from the publishable narration.
    filtered_scenes: list[dict[str, Any]] = []
    for scene in scene_list:
        scene_number = int(scene.get("scene_number", 0))
        narration = str(scene.get("narration", ""))
        scene_reports = [item for item in report if item["scene_number"] == scene_number]
        for item in scene_reports:
            if item["status"] == "Supported":
                continue
            claim_text = item["claim_text"]
            if claim_text and claim_text in narration:
                narration = narration.replace(claim_text, " ")
            else:
                # Fail closed: an unalignable unverified claim makes the scene unsafe.
                narration = ""
                issues.append(f"{item['claim_id']}: entire scene narration removed because claim text could not be aligned")
                break
        scene["narration"] = " ".join(narration.split())
        if scene["narration"]:
            # Citation IDs on a scene are narrowed to sources that actually supported retained claims.
            scene["citation_ids"] = sorted({
                source_id
                for item in scene_reports
                if item["status"] == "Supported"
                for source_id in item["citation_ids"]
            })
            filtered_scenes.append(scene)

    cleaned_script = dict(script)
    cleaned_script["scenes"] = filtered_scenes
    cleaned_script["citations"] = [
        {
            "source_id": source_id,
            "title": sources[source_id]["title"],
            "url": sources[source_id]["url"],
            "publisher": sources[source_id]["publisher"],
        }
        for source_id in sorted(citation_ids_used)
    ]
    citation_accuracy = not issues and all(
        item["status"] != "Supported" or bool(item["citation_ids"])
        for item in report
    )
    status_value = "needs_review" if issues else (
        "passed_with_removals" if removed_count else "passed"
    )
    return FactCheckResult(
        status=status_value,
        original_claim_count=len(extracted),
        supported_claim_count=supported_count,
        unsupported_claim_count=unsupported_count,
        needs_more_evidence_count=needs_count,
        removed_claim_count=removed_count,
        citation_accuracy=citation_accuracy,
        citation_issues=issues,
        claims=report,
        script=cleaned_script,
    )


class FactCheckingService:
    """Extract atomic claims, verify them against retrieved evidence, and filter unsafe claims."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        extraction_prompt: str | None = None,
        verification_prompt: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.extraction_prompt = extraction_prompt
        self.verification_prompt = verification_prompt
        self.transport = transport

    async def _complete_json(
        self,
        client: httpx.AsyncClient,
        system_prompt: str,
        user_payload: dict[str, Any],
    ) -> dict[str, Any]:
        response = await client.post(
            f"{self.settings.openai_base_url.rstrip('/')}/chat/completions",
            headers={
                "Authorization": f"Bearer {self.settings.openai_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.settings.content_model,
                "temperature": 0,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
                ],
            },
        )
        response.raise_for_status()
        return _extract_json_content(response.json())

    async def verify_script(
        self,
        script: Mapping[str, Any],
        evidence_sources: Sequence[Mapping[str, Any]],
    ) -> dict[str, Any]:
        if self.settings.content_provider.lower() != "openai":
            raise ValueError("CONTENT_PROVIDER currently supports only openai")
        if not self.settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is not configured")

        scenes = _script_scenes(script)
        sources = _normalize_sources(evidence_sources)
        extraction_prompt = self.extraction_prompt or _load_prompt("claim_extraction_prompt.txt")
        verification_prompt = self.verification_prompt or _load_prompt("factcheck_prompt.txt")
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(60.0, connect=10.0),
            transport=self.transport,
        ) as client:
            try:
                extraction_payload = await self._complete_json(
                    client,
                    extraction_prompt,
                    {"script_scenes": scenes, "output_schema": {
                        "claims": [{"claim_id": "C1", "scene_number": 1, "exact_text": "verbatim exact substring of narration"}]
                    }},
                )
                extraction = ClaimExtraction.model_validate(extraction_payload)
                if not extraction.claims:
                    raise ValueError("No factual claims were extracted; refusing to mark the script verified")
                scene_text = {int(scene.get("scene_number", i + 1)): str(scene["narration"]) for i, scene in enumerate(scenes)}
                for claim in extraction.claims:
                    if claim.scene_number not in scene_text or claim.exact_text not in scene_text[claim.scene_number]:
                        raise ValueError(f"Extracted claim {claim.claim_id} is not an exact substring of its scene")
                verification_payload = await self._complete_json(
                    client,
                    verification_prompt,
                    {
                        "claims": [claim.model_dump() for claim in extraction.claims],
                        "evidence_sources": list(sources.values()),
                        "allowed_status_values": ["Supported", "Unsupported", "Needs More Evidence"],
                        "output_schema": {
                            "verdicts": [{
                                "claim_id": "exact claim ID",
                                "status": "Supported | Unsupported | Needs More Evidence",
                                "reason": "brief evidence-grounded rationale",
                                "citation_assessments": [{
                                    "source_id": "exact supplied source ID",
                                    "supports_claim": True,
                                    "evidence_excerpt": "verbatim supporting excerpt from that source",
                                }],
                            }]
                        },
                    },
                )
                verification = VerificationBatch.model_validate(verification_payload)
            except (httpx.HTTPError, ValidationError, ValueError, RuntimeError) as exc:
                logger.exception("Fact-checking failed validation or provider request")
                raise RuntimeError(f"Fact-checking failed closed: {exc}") from exc

        result = _apply_verdicts(script, extraction.claims, verification.verdicts, sources)
        return result.model_dump()

    async def verify_and_save(
        self,
        pool: asyncpg.Pool,
        generation_job_id: UUID,
        script: Mapping[str, Any],
        evidence_sources: Sequence[Mapping[str, Any]],
    ) -> dict[str, Any]:
        result = await self.verify_script(script, evidence_sources)
        async with pool.acquire() as connection:
            await connection.execute(
                """
                INSERT INTO public.fact_check_results
                    (generation_job_id, status, report)
                VALUES ($1, $2, $3::jsonb)
                ON CONFLICT (generation_job_id) DO UPDATE SET
                    status = EXCLUDED.status,
                    report = EXCLUDED.report,
                    updated_at = now()
                """,
                generation_job_id,
                result["status"],
                json.dumps(result, ensure_ascii=False),
            )
        return result
