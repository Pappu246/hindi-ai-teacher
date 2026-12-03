"""Checkpointed, content-driven orchestration. Providers remain replaceable in tests."""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Awaitable, Callable
from app.services.content import ContentGenerationService
from app.services.arithmetic import numeric_equality_issue, symbolic_formula_issue
from app.services.coverage import CoverageService, coverage_report
from app.services.scope_review import ScopeReviewService, ScopeValidationError
from app.services.scope_context import resolve_scope_context
from app.services.fact_checking import FactCheckingService
from app.services.research import ResearchService
from app.services.tts import SarvamTTSService
from app.services.video import VideoAssemblyService


class NeedsReview(ValueError):
    """Recoverable content failure: retain checkpoints and require explicit resume."""


class Cancelled(Exception):
    pass


def fingerprint(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def require_verified_narration(script: dict, verification: dict) -> None:
    """Do not let claim extraction omissions silently pass the delivery gate."""
    if verification["status"] != "passed" or not verification["citation_accuracy"]:
        raise NeedsReview("Unsupported content or invalid citations require targeted correction")
    # Apply the independent negative guard at delivery too: an old cached
    # Supported verdict must not bypass a newly introduced correctness check.
    for claim in verification["claims"]:
        arithmetic_issue = numeric_equality_issue(claim["claim_text"])
        if arithmetic_issue:
            raise NeedsReview(arithmetic_issue)
        # Same rationale: a cached Supported verdict must not bypass the new
        # symbolic/unit-formula guard. Re-checkable from claim text alone.
        symbolic_issue = symbolic_formula_issue(claim["claim_text"])
        if symbolic_issue:
            raise NeedsReview(symbolic_issue)
    for scene in script["scenes"]:
        text = scene["narration"]
        covered = bytearray(len(text))
        # Only a closed set of standalone opening salutations is non-factual.
        # Do not trust model-proposed "nonfactual" spans or exempt the sentence
        # following a greeting: it may contain an unsupported assertion.
        greeting = re.match(r"^\s*(?:नमस्ते|नमस्कार|Hello)[!।.]\s+", text)
        if greeting:
            covered[:greeting.end()] = b"\1" * greeting.end()
        for claim in verification["claims"]:
            if claim["scene_number"] != scene["scene_number"] or claim["status"] != "Supported" or not claim["citation_ids"]:
                continue
            exact = claim["claim_text"]
            if not exact:
                continue
            for match in re.finditer(re.escape(exact), text):
                covered[match.start():match.end()] = b"\1" * (match.end() - match.start())
        if any(char.isalnum() and not covered[i] for i, char in enumerate(text)):
            raise NeedsReview("Claim extraction left unverified narration; delivery blocked")


def select_revision_questions(sections: list[dict]) -> list[dict]:
    """Pick exactly three revision questions spread across the whole lesson.

    Selects one question from the first, middle, and last subtopic (by index) so
    the final lesson carries exactly three questions regardless of how many
    subtopics contributed candidates. A pure function, independently testable.
    """
    questions = [section["script"]["revision_questions"] for section in sections]
    return [questions[round(i * (len(questions) - 1) / 2)][i] for i in range(3)]


class Pipeline:
    def __init__(self, store: Any, *, coverage=None, scope_review=None, research=None, content=None, facts=None, tts=None, video=None, notes=None):
        self.store = store
        self.coverage = coverage or CoverageService()
        self.scope_review = scope_review or ScopeReviewService()
        self.research = research or ResearchService()
        self.content = content or ContentGenerationService()
        self.facts = facts or FactCheckingService()
        self.tts = tts or SarvamTTSService()
        self.video = video or VideoAssemblyService()
        if notes is None:
            from app.services.notes import NotesService
            notes = NotesService()
        self.notes = notes

    async def cached(self, key: str, inputs: Any, call: Callable[[], Awaitable[Any]],
                     *, validate: Callable[[Any], Awaitable[bool]] | None = None) -> Any:
        await self.store.check_cancelled()
        key = f"v1/{key}/{fingerprint(inputs)}"
        value = await self.store.get(key)
        stale = value is not None
        if value is not None and (validate is None or await validate(value)):
            return value
        await self.store.check_cancelled()
        value = await call()
        # Replace only an explicitly invalidated artifact, after regeneration
        # succeeds. Other completed stages remain immutable and reusable.
        if stale:
            await self.store.replace(key, value)
        else:
            await self.store.put(key, value)
        return value

    async def run(self, job: dict) -> dict:
        topic, level, job_id = job["topic"], job["education_level"], str(job["id"])
        language_mode = str(job.get("language_mode") or "hi-en")
        await self.store.progress("planning", {})
        scope_context = job.get("scope_context")
        try:
            if isinstance(scope_context, str):
                scope_context = json.loads(scope_context)
            # Validate persisted job context before it reaches either model.
            # API validation is not a substitute for checking durable queue data.
            scope_context = resolve_scope_context(scope_context).model_dump()
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            await self.store.progress("needs_review", {
                "scope_context_error": error[:1600], "scope_gate": "blocked",
            })
            raise NeedsReview(f"Invalid topic scope context: {error}") from exc
        try:
            plan = await self.cached("plan", [topic, level, scope_context],
                lambda: self.coverage.plan(topic, level, scope_context=scope_context))
        except (ValueError, RuntimeError) as exc:
            # Invalid planner output or configuration must stop before research.
            # Transport exceptions are deliberately not swallowed so Celery can retry them.
            error = f"{type(exc).__name__}: {exc}"
            await self.store.progress("needs_review", {
                "scope_plan_error": error[:1600], "scope_gate": "blocked",
            })
            raise NeedsReview(f"Topic scope planning failed: {error}") from exc
        try:
            # Structural validation is repeated even when the plan came from cache.
            self.scope_review.validate_plan(topic, level, plan)
            audit_inputs = [self.scope_review.VERSION, topic, level, plan, scope_context]
            audit = await self.cached(
                "scope-audit", audit_inputs,
                lambda: self.scope_review.review(topic, level, plan, scope_context=scope_context),
            )
            # Re-check cached audit identity, schema, references and blocking findings.
            audit = self.scope_review.validate_audit(topic, level, plan, audit)
        except ScopeValidationError as exc:
            # Only validation failures become manual review; transient provider errors
            # must reach the Celery task unchanged so its retry policy can run.
            error = f"{type(exc).__name__}: {exc}"
            await self.store.progress("needs_review", {
                "plan": plan, "scope_audit_error": error[:1600], "scope_gate": "blocked",
            })
            raise NeedsReview(
                f"Independent topic scope validation failed: {error}"
            ) from exc
        await self.store.progress("planning", {
            "plan": plan, "scope_audit": audit, "scope_gate": "passed",
        })
        sections = []
        for index, subtopic in enumerate(plan["subtopics"]):
            details = {"total_subtopics": len(plan["subtopics"]), "completed_subtopics": index,
                       "current_subtopic": subtopic["id"]}
            await self.store.progress("researching", details)

            async def research():
                sources = {}
                # One provider call per subtopic: pass the subtopic's own
                # queries through instead of re-wrapping each into three more.
                for source in await self.research.search(
                    subtopic["title"], level, queries=subtopic["research_queries"]
                ):
                    if source.trust_score < 1:
                        continue
                    item = source.to_dict()
                    item["source_id"] = "src-" + fingerprint(item["url"])[:20]
                    sources[item["source_id"]] = item
                if not sources:
                    report = coverage_report(plan, sections)
                    report["last_failure"] = f"No trusted evidence for {subtopic['id']}"
                    await self.store.progress("needs_review", {**details, "coverage": report})
                    raise NeedsReview(report["last_failure"])
                return list(sources.values())

            evidence = await self.cached(f"research/{subtopic['id']}", subtopic, research)
            section = None
            feedback = None
            # Two targeted attempts, not a duration or scene cap. Explicit resume can retry
            # review failures without discarding other subtopics or paid audio assets.
            for attempt in range(2):
                await self.store.progress("drafting", details)
                scope = {"topic_scope": plan["scope"], "subtopic": subtopic,
                         "previous": plan["subtopics"][index-1]["title"] if index else None,
                         "next": plan["subtopics"][index+1]["title"] if index+1 < len(plan["subtopics"]) else None,
                         "correction_feedback": feedback}
                script = await self.cached(f"script/{subtopic['id']}/{attempt}", [scope, evidence, language_mode],
                    lambda: self.content.generate_script(topic, level, evidence, scope=scope, language_mode=language_mode))
                await self.store.progress("verifying", details)
                verification = await self.cached("facts", [script, evidence], lambda: self.facts.verify_script(script, evidence))
                assessment = {"subtopic_id": subtopic["id"], "complete": False, "assessments": []}
                try:
                    require_verified_narration(script, verification)
                    # Verify visible teaching text and quiz answers too, not only the voice-over.
                    surfaces = {"scenes": [{"scene_number": s["scene_number"],
                        "narration": s["title"] + " " + " ".join(s["on_screen_text"]) + " " + s["visual_description"],
                        "citation_ids": s["citation_ids"]} for s in script["scenes"]]}
                    surfaces["scenes"].extend({"scene_number": len(script["scenes"]) + i + 1,
                        "narration": q["question"] + " " + q["answer"] + " " + q["explanation"],
                        "citation_ids": [s["source_id"] for s in evidence]} for i, q in enumerate(script["revision_questions"]))
                    surface_report = await self.cached("surfaces", [surfaces, evidence], lambda: self.facts.verify_script(surfaces, evidence))
                    require_verified_narration(surfaces, surface_report)
                    assessment = await self.cached("assessment", [subtopic, script, verification],
                        lambda: self.coverage.assess(subtopic, script, verification))
                    if not assessment["complete"]:
                        raise NeedsReview(json.dumps(assessment, ensure_ascii=False))
                    publishable = verification["script"]
                    source_metadata = {c["source_id"]: c for c in publishable["citations"]}
                    source_metadata.update({c["source_id"]: c for c in surface_report["script"].get("citations", [])})
                    publishable["citations"] = list(source_metadata.values())
                    section = {"script": publishable, "verification": verification,
                               "surface_verification": surface_report, "coverage": assessment}
                    break
                except NeedsReview as exc:
                    feedback = str(exc)
            if section is None:
                failed_section = {"script": script, "verification": verification, "coverage": assessment}
                report = coverage_report(plan, [*sections, failed_section])
                report["last_failure"] = feedback
                await self.store.progress("needs_review", {**details, "coverage": report})
                raise NeedsReview(f"Incomplete subtopic {subtopic['id']}: {feedback}")
            sections.append(section)
            await self.store.progress("validating", {**details, "completed_subtopics": index+1,
                                                       "coverage": coverage_report(plan, sections)})

        pre_media_report = coverage_report(plan, sections)
        if not pre_media_report["complete"]:
            await self.store.progress("needs_review", {"coverage": pre_media_report})
            raise NeedsReview("Scope contains incomplete or repeated teaching; delivery blocked before TTS")

        # Global numbering is stable; retain local claim provenance inside each section.
        combined = dict(sections[0]["script"])
        combined["scenes"] = []
        citations = {}
        for section in sections:
            for scene in section["script"]["scenes"]:
                combined["scenes"].append({**scene, "scene_number": len(combined["scenes"]) + 1,
                                           "subtopic_id": section["coverage"]["subtopic_id"]})
            citations.update({c["source_id"]: c for c in section["script"]["citations"]})
        combined["citations"] = list(citations.values())
        combined["estimated_duration_seconds"] = sum(s["duration_seconds"] for s in combined["scenes"])
        # Select across the whole lesson, not three questions per subtopic in final output.
        combined["revision_questions"] = select_revision_questions(sections)
        await self.store.progress("tts", {"estimated_duration_seconds": combined["estimated_duration_seconds"],
            "coverage": coverage_report(plan, sections)})
        audio = await self.cached("audio", combined, lambda: self.tts.synthesize_script(job_id, combined, checkpoint=self))
        await self.store.progress("rendering", {})
        video_validator = getattr(self.video, "validate_delivery", None)
        rendered = await self.cached("video", [combined, audio],
            lambda: self.video.assemble_and_store(job_id, combined, audio, checkpoint=self),
            validate=(lambda value: video_validator(job_id, value)) if video_validator else None)
        await self.store.progress("validating", {})
        # Rendering must return exact original scene IDs, not infer delivery from the script.
        rendered_ids = rendered.get("rendered_scene_numbers", [])
        offset = 0
        final_sections = []
        for section in sections:
            copy = {**section, "script": {**section["script"], "scenes": []}}
            for scene in section["script"]["scenes"]:
                offset += 1
                copy["script"]["scenes"].append({**scene, "scene_number": offset})
            final_sections.append(copy)
        report = coverage_report(plan, final_sections, rendered_ids, rendered["duration_seconds"])
        if not report["complete"]:
            await self.store.progress("needs_review", {"coverage": report})
            raise NeedsReview("Final rendered scenes do not cover the verified scope")
        notes = await self.cached("notes", combined, lambda: self.notes.generate(job_id, combined))
        result = {**rendered, **notes, "script": combined, "plan": plan, "coverage": report,
                  "revision_questions": combined["revision_questions"], "status": "completed"}
        await self.store.complete(result)
        return result
