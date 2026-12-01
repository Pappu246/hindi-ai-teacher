"""Offline release challenges for PR #10. Never calls live providers or databases.

Exit 1 means a release criterion FAILED, not that this harness crashed.
Run from repo root: .venv/bin/python docs/audit/reproduce_release_findings.py
"""
from __future__ import annotations
import argparse
import asyncio
from copy import deepcopy
import json
from pathlib import Path
import sys
import time
import tracemalloc
from uuid import uuid4
from unittest.mock import patch
from celery.exceptions import Retry

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
import httpx
from app.core.config import Settings
from app.services.content import get_language_policy
from app.services.coverage import TopicPlan, Subtopic, AssessmentBatch, validate_assessments, coverage_report
from app.services.fact_checking import _apply_verdicts, ExtractedClaim, ClaimVerdict, CitationAssessment
from app.services.pipeline import Pipeline, NeedsReview, require_verified_narration
from app.services.video import VideoAssemblyService
from app.tasks.celery_app import celery_app
from app.tasks import pipeline as registered_pipeline, video as registered_video
from tests.test_dynamic_pipeline import MemoryStore, FakeProviders

EXPECTED = ["Database Normalization", "Functional Dependencies", "Candidate Keys", "1NF", "2NF", "3NF", "BCNF", "Decomposition", "Lossless Join", "Dependency Preservation", "Practical Database Examples"]
RESULTS = []


def record(identifier, status, observed, boundary):
    RESULTS.append({"id": identifier, "status": status, "observed": observed, "boundary": boundary})


def checked_claim(text, evidence="A candidate key is a minimal superkey.", source_id="src", excerpt=None, status="Supported"):
    script = {"scenes": [{"scene_number": 1, "narration": text, "citation_ids": ["src"]}]}
    verdict = ClaimVerdict(claim_id="c1", status=status, reason="Controlled verifier response for adversarial testing.", citation_assessments=[CitationAssessment(source_id=source_id, supports_claim=True, evidence_excerpt=excerpt if excerpt is not None else evidence)])
    report = _apply_verdicts(script, [ExtractedClaim(claim_id="c1", scene_number=1, exact_text=text)], [verdict], {"src": {"source_id":"src", "title":"Original fixture source", "url":"https://example.edu/audit-fixture", "publisher":"Fixture publisher", "evidence":evidence}}).model_dump()
    return script, report


def objective(sub_id="s1", title="Lossless Join"):
    return Subtopic.model_validate({"id":sub_id, "title":title, "research_queries":[title], "objectives":[{"id":"o-"+sub_id, "description":"Teach " + title + " with a worked decomposition example", "kind":"example"}]})


def assess(sub, script, verification):
    batch = AssessmentBatch.model_validate({"assessments":[{"objective_id":sub.objectives[0].id, "status":"covered", "reason":"Controlled overconfident coverage verdict.", "scene_number":1, "teaching_excerpt":script["scenes"][0]["narration"], "claim_ids":["c1"]}]})
    return validate_assessments(sub, script, verification, batch)


def challenges():
    script, verification = checked_claim("A candidate key is a minimal superkey.")
    sub = objective()
    shallow = assess(sub, script, verification)
    record("R02-semantic-depth", "FAIL" if shallow["complete"] else "PASS", {"objective":sub.objectives[0].description,"actual_narration":script["scenes"][0]["narration"],"accepted_complete":shallow["complete"]}, "Calls production validate_assessments with a deliberately wrong model verdict. No worked example or lossless-join explanation exists.")
    plan = TopicPlan.model_validate({"topic":"DBMS Normalization", "education_level":"graduation", "scope":"Full undergraduate DBMS normalization", "subtopics":[objective("s1", "Database Normalization").model_dump()]})
    section = {"script":script,"verification":verification,"coverage":assess(objective("s1", "Database Normalization"),script,verification)}
    report = coverage_report(plan.model_dump(), [section], [1], 60)
    record("R03-original-scope-omission", "FAIL" if report["complete"] else "PASS", {"identified":1,"required_by_audit":len(EXPECTED),"unplanned_requirements":EXPECTED[1:],"accepted_complete":report["complete"]}, "Planner omitted ten requested requirements. Production plan schema/report has no independent expected-scope contract.")
    repeated_plan = {"subtopics":[objective("s1").model_dump(),objective("s2", "Dependency Preservation").model_dump()]}
    repeated = [{"script":script,"verification":verification,"coverage":assess(objective(s,title),script,verification)} for s,title in [("s1","Lossless Join"),("s2","Dependency Preservation")]]
    repeat_report = coverage_report(repeated_plan,repeated,[1],120)
    record("R04-repeated-explanation", "FAIL" if repeat_report["complete"] else "PASS", {"identical_explanations":2,"accepted_complete":repeat_report["complete"]}, "Different required objectives accept the identical unrelated teaching span; no repetition/depth cross-check.")
    for identifier,text,evidence in [("R05-incorrect-definition","A candidate key is any non-minimal superkey.","A candidate key is a minimal superkey."),("R06-incorrect-formula","2 + 2 = 5.","2 + 2 = 4.")]:
        wrong, check = checked_claim(text,evidence)
        accepted = True
        try: require_verified_narration(wrong,check)
        except NeedsReview: accepted = False
        record(identifier,"FAIL" if accepted else "PASS",{"claim":text,"actual_retrieved_evidence":evidence,"verifier_status":check["status"],"delivery_span_gate_accepts":accepted},"Controlled incorrect LLM verdict passes real excerpt-presence checks; this demonstrates absent independent entailment, not a measured live model error rate.")
    for identifier,kwargs in [("C01-invalid-citation",{"source_id":"invented"}),("C02-fabricated-excerpt",{"excerpt":"Text absent from the source"}),("C03-unsupported-claim",{"status":"Unsupported"})]:
        value, check = checked_claim("A candidate key is a minimal superkey.",**kwargs)
        blocked = False
        try: require_verified_narration(value,check)
        except NeedsReview: blocked = True
        record(identifier,"PASS" if blocked else "FAIL",{"delivery_blocked":blocked},"Production excerpt/citation/status safeguards.")
    record("C04-source-attribution", "PASS" if verification["script"]["citations"][0]["title"]=="Original fixture source" else "FAIL",verification["script"]["citations"],"Metadata rebuilt from supplied retrieved source records; does not establish real publisher authenticity.")
    decorated = deepcopy(script)
    decorated["scenes"][0]["narration"] = "नमस्ते! " + decorated["scenes"][0]["narration"]
    blocked = False
    try: require_verified_narration(decorated,verification)
    except NeedsReview: blocked = True
    record("R07-nonfactual-span-overblocking","FAIL" if blocked else "PASS",{"greeting_with_valid_factual_claim_rejected":blocked},"Claim extractor explicitly omits greetings, while full-span gate requires their alphanumeric characters to be claims. Safety remains conservative, but normal teacher-style delivery is blocked.")
    missing = coverage_report({"subtopics":[objective().model_dump()]},[],[],60)
    record("C05-missing-planned-subtopic","PASS" if not missing["complete"] else "FAIL",missing,"Detects missing planned scope; not scope omitted by planner.")
    partial = {**section,"coverage":{**section["coverage"],"complete":False}}
    partial_report = coverage_report(plan.model_dump(),[partial],[1],60)
    record("C06-explicit-partial","PASS" if not partial_report["complete"] else "FAIL",{"complete":partial_report["complete"]},"Blocks partial content when assessor actually labels it partial.")
    required={"hindi_ai_teacher.generate_topic","hindi_ai_teacher.dispatch","hindi_ai_teacher.assemble_video","hindi_ai_teacher.health_check"}
    tasks=sorted(required.intersection(celery_app.tasks))
    record("C07-task-registration","PASS" if set(tasks)==required else "FAIL",{"tasks":tasks,"task_time_limit":celery_app.conf.task_time_limit,"task_soft_time_limit":celery_app.conf.task_soft_time_limit,"visibility_timeout":celery_app.conf.broker_transport_options.get("visibility_timeout")},"In-process registry/config only; no Redis worker was started.")


async def stale_render():
    store=MemoryStore()
    cached=Pipeline(store,coverage=object(),research=object(),content=object(),facts=object(),tts=object(),video=object(),notes=object())
    job=str(uuid4())
    scene={"scene_number":1,"title":"Audit scene","narration":"This is a synthetic audit fixture.","on_screen_text":["Audit"],"visual_description":"A test slide."}
    audio=[{"scene_number":1,"part_number":1,"storage_path":f"{job}/audio/test.wav"}]
    async def original(): return {"storage_path":f"{job}/video/deleted-chunk.mp4","duration":1.0}
    await cached.cached("render/1",[scene,audio],original)
    renders=0
    async def render(*args):
        nonlocal renders
        renders+=1
    service=VideoAssemblyService(Settings(supabase_url="https://audit.invalid",supabase_service_role_key="audit-placeholder",supabase_db_url="postgres://fixture"),transport=httpx.MockTransport(lambda req:httpx.Response(404,request=req)))
    service._render_remotion=render
    failures=0
    for _ in range(2):
        try: await service.assemble_and_store(job,{"scenes":[scene]},audio,checkpoint=cached)
        except httpx.HTTPStatusError: failures+=1
    record("R08-stale-render-checkpoint","FAIL" if failures==2 and renders==0 else "PASS",{"resume_failures":failures,"rerender_attempts":renders},"Two retries with cached chunk whose private object is gone; production assembly never invalidates cache. Storage is mocked, not real Supabase.")


async def real_httpx_retry_chain():
    async def delayed(reader, writer):
        try:
            await reader.read(4096)
            await asyncio.sleep(0.2)
        finally:
            writer.close()
    server = await asyncio.start_server(delayed, "127.0.0.1", 0)
    captured = None
    async with server:
        port = server.sockets[0].getsockname()[1]
        try:
            async with httpx.AsyncClient(timeout=0.01, trust_env=False) as client:
                await client.get(f"http://127.0.0.1:{port}/audit-timeout")
        except httpx.ReadTimeout as exc:
            captured = exc
    assert captured is not None, "Loopback timeout fixture did not trigger"
    chain, cause = [], captured
    while cause is not None:
        chain.append(type(cause).__module__ + "." + type(cause).__name__)
        cause = cause.__cause__
    events = []
    async def execute(job_id):
        raise RuntimeError("Provider wrapper around a real loopback HTTP timeout") from captured
    async def mark_failed(job_id): events.append("marked_failed")
    def retry(**kwargs):
        events.append("retried")
        raise Retry("Audit sentinel")
    def invoke():
        with patch.object(registered_pipeline,"execute",execute), patch.object(registered_pipeline,"mark_failed",mark_failed), patch.object(registered_pipeline.generate_topic,"retry",retry):
            try: registered_pipeline.generate_topic.run(str(uuid4()))
            except (Retry,RuntimeError): pass
    await asyncio.to_thread(invoke)
    record("R11-real-httpx-cause-chain-retry", "PASS" if "retried" in events else "FAIL", {"real_exception_chain":chain,"worker_events":events}, "Real loopback httpx timeout, no external provider. Task execute/DB failure persistence are mocked. Worker walks to httpcore cause and loses httpx transient type, so a recoverable timeout becomes failed.")


class DBMSFixture(FakeProviders):
    async def plan(self,topic,level):
        value=await super().plan(topic,level)
        for sub,title in zip(value["subtopics"],EXPECTED):
            sub["title"]=title
            sub["objectives"][0]["description"]="Audit fixture for " + title
        return value
    async def generate_script(self,topic,level,evidence,*,scope):
        value=await super().generate_script(topic,level,evidence,scope=scope)
        value["language_policy"]=get_language_policy(level).model_dump()
        value["scenes"][0]["title"]=scope["subtopic"]["title"]
        value["scenes"][0]["narration"]="यह केवल mocked orchestration fixture है: " + scope["subtopic"]["title"] + "। यह वास्तविक शिक्षण नहीं है।"
        return value


async def simulations():
    for name,count,seconds in [("small",1,60),("medium",6,150),("large",11,180),("undergraduate",11,300)]:
        store,fake=MemoryStore(),DBMSFixture(count,seconds)
        worker=Pipeline(store,coverage=fake,research=fake,content=fake,facts=fake,tts=fake,video=fake,notes=fake)
        job={"id":str(uuid4()),"topic":"DBMS Normalization","education_level":"graduation"}
        tracemalloc.start();started=time.perf_counter()
        result=await worker.run(job)
        first=deepcopy(fake.calls)
        await worker.run(job)
        _,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
        record("M-"+name,"PASS" if first==fake.calls and len(result["revision_questions"])==3 else "FAIL",{"subtopics":count,"simulated_duration_seconds":result["duration_seconds"],"revision_questions":len(result["revision_questions"]),"no_provider_calls_on_repeat":first==fake.calls,"wall_seconds":round(time.perf_counter()-started,4),"python_tracemalloc_peak_bytes":peak},"ALL providers, fact/semantic verdicts, audio/video, storage, DB and PDF generation are mocked. Measures orchestration metadata only, NOT rendering memory, audio quality or educational coverage.")


async def main():
    challenges()
    await stale_render()
    await real_httpx_retry_chain()
    await simulations()
    output={"audited_pr_head":"3d1cb92d7eec5156a28faf53d56637aca841e0da","live_generation":"NOT TESTED","results":RESULTS}
    args=argparse.ArgumentParser();args.add_argument('--output',type=Path);options=args.parse_args()
    text=json.dumps(output,ensure_ascii=False,indent=2)
    print(text)
    if options.output: options.output.write_text(text+'\n')
    return 1 if any(r['status']=='FAIL' for r in RESULTS) else 0


if __name__=='__main__':
    raise SystemExit(asyncio.run(main()))
