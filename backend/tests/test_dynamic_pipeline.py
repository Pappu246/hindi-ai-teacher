"""Deterministic orchestration/contract tests, NOT provider-backed E2E evidence."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4
import os
import json
import httpx
import pytest
from app.services.content import GeneratedScript
from app.services.coverage import (TopicPlan, Subtopic, AssessmentBatch, validate_assessments, coverage_report)
from app.services.scope_review import ScopeReviewService
from app.services.pipeline import Pipeline, NeedsReview, Cancelled, require_verified_narration
from app.services.notes import full_notes, write_pdf
from app.services.video import VideoAssemblyService, build_subtitle_cues
from app.services.tts import split_text
from tests.test_content import valid_response


class MemoryStore:
    def __init__(self):
        self.values, self.events, self.result = {}, [], None
        self.cancelled = False
    async def get(self, key): return deepcopy(self.values.get(key))
    async def put(self, key, value): self.values[key] = deepcopy(value)
    async def check_cancelled(self):
        if self.cancelled: raise Cancelled()
    async def progress(self, stage, details): self.events.append((stage, deepcopy(details)))
    async def complete(self, result): self.result = deepcopy(result)


def subtopic(i):
    return {"id": f"s{i}", "title": f"Concept {i}", "research_queries": [f"Concept {i}"],
            "objectives": [{"id": f"o{i}", "kind": "concept", "description": f"Explain the mechanism of concept {i}"}]}


def verified(script):
    return {"status": "passed", "citation_accuracy": True,
            "claims": [{"claim_id": f"c{s['scene_number']}", "scene_number": s["scene_number"],
                        "claim_text": s["narration"], "status": "Supported", "citation_ids": ["src"]}
                       for s in script["scenes"]], "script": deepcopy(script)}


class FakeProviders:
    def __init__(self, count, seconds=10, repair=False, render_missing=False):
        self.count, self.seconds = count, seconds
        self.calls = {k: 0 for k in ['plan','research','content','facts','assess','tts','video','notes']}
        self.repair, self.render_missing = repair, render_missing
    async def plan(self, topic, level, *, scope_context=None):
        self.calls['plan'] += 1
        return {"topic": topic, "education_level": level, "scope": "Full relevant conceptual scope", "subtopics": [subtopic(i) for i in range(self.count)], "exclusions": []}
    async def search(self, query, level, *, queries=None):
        self.calls['research'] += 1
        return [SimpleNamespace(trust_score=1, to_dict=lambda: {"url":"https://ncert.nic.in/science", "title":"NCERT", "publisher":"NCERT", "content":"Trusted test evidence", "trust_score":1})]
    async def generate_script(self, topic, level, evidence, *, scope, language_mode="hi-en"):
        self.calls['content'] += 1
        script = valid_response()
        script['topic'], script['education_level'] = topic, level
        script['language_mode'] = language_mode
        script['scenes'] = script['scenes'][:1]
        script['scenes'][0]['duration_seconds'] = self.seconds
        script['estimated_duration_seconds'] = self.seconds
        script['scenes'][0]['narration'] += scope['subtopic']['id']
        if scope['correction_feedback']: script['scenes'][0]['narration'] += ' संशोधित उदाहरण।'
        return script
    async def verify_script(self, script, evidence):
        self.calls['facts'] += 1
        return verified(script)
    async def assess(self, sub, script, verification):
        self.calls['assess'] += 1
        complete = not (self.repair and sub['id']=='s1' and self.calls['assess']==2)
        return {"subtopic_id":sub['id'], "complete":complete, "assessments":[]}
    async def synthesize_script(self, job_id, script, *, checkpoint):
        self.calls['tts'] += 1
        return [{"scene_number":s['scene_number']} for s in script['scenes']]
    async def assemble_and_store(self, job_id, script, audio, *, checkpoint):
        self.calls['video'] += 1
        return {"duration_seconds":sum(s['duration_seconds'] for s in script['scenes']),
                "rendered_scene_numbers": [s['scene_number'] for s in script['scenes']][1 if self.render_missing else 0:],
                "video_path":"test/final.mp4", "subtitles_path":"test/hi.srt", "subtitles_vtt_path":"test/hi.vtt"}
    async def generate(self, job_id, script):
        self.calls['notes'] += 1
        return {"notes":full_notes(script), "pdf_notes_path":"test/notes.pdf"}


class FakeScopeReview:
    VERSION = ScopeReviewService.VERSION
    def validate_plan(self, topic, level, plan):
        return ScopeReviewService.validate_plan(topic, level, plan)
    def validate_audit(self, topic, level, plan, audit):
        return ScopeReviewService.validate_audit(topic, level, plan, audit)
    async def review(self, topic, level, plan, scope_context=None):
        return {
            "topic": topic, "education_level": level,
            "plan_fingerprint": ScopeReviewService.fingerprint_plan(topic, level, plan),
            "complete": True, "summary": "Mock audit confirms the fixture scope.",
            "expected_scope": [
                {"title": item["title"], "rationale": "This is a required learning area for the requested topic and level.",
                 "covered_by_subtopic_id": item["id"], "covered_by_objective_ids": [objective["id"] for objective in item["objectives"]]}
                for item in plan["subtopics"]
            ],
            "findings": [],
        }


def pipeline(store, fake):
    return Pipeline(store, coverage=fake, scope_review=FakeScopeReview(), research=fake,
                    content=fake, facts=fake, tts=fake, video=fake, notes=fake)


@pytest.mark.parametrize('count,seconds,level', [(1,2,'class_6_8'), (6,120,'class_9_10'), (25,150,'class_11_12'), (75,300,'graduation')])
@pytest.mark.asyncio
async def test_small_medium_large_btech_dynamic_mocked_pipeline(count, seconds, level):
    store, fake = MemoryStore(), FakeProviders(count, seconds)
    result = await pipeline(store, fake).run({'id':str(uuid4()),'topic':'Test topic','education_level':level})
    assert len(result['script']['scenes']) == count
    assert result['duration_seconds'] == count * seconds
    assert result['coverage']['complete'] and result['coverage']['render_validated']
    assert len(result['revision_questions']) == 3
    assert store.result['status'] == 'completed'
    assert len(result['coverage']['covered_subtopics']) == count


@pytest.mark.asyncio
async def test_idempotent_rerun_does_not_repeat_providers():
    store, fake = MemoryStore(), FakeProviders(3)
    worker = pipeline(store, fake)
    job = {'id':str(uuid4()), 'topic':'Test topic', 'education_level':'class_9_10'}
    await worker.run(job)
    before = dict(fake.calls)
    await worker.run(job)
    assert fake.calls == before


@pytest.mark.asyncio
async def test_targeted_repair_preserves_valid_subtopics():
    store, fake = MemoryStore(), FakeProviders(3, repair=True)
    await pipeline(store, fake).run({'id':str(uuid4()), 'topic':'Test topic', 'education_level':'class_9_10'})
    assert fake.calls['content'] == 4
    assert fake.calls['research'] == 3


@pytest.mark.asyncio
async def test_missing_rendered_scene_blocks_completion_and_notes():
    store, fake = MemoryStore(), FakeProviders(3, render_missing=True)
    with pytest.raises(NeedsReview, match='rendered scenes'):
        await pipeline(store, fake).run({'id':str(uuid4()), 'topic':'Test topic', 'education_level':'class_9_10'})
    assert store.result is None
    assert fake.calls['notes'] == 0


@pytest.mark.asyncio
async def test_cancellation_prevents_provider_calls():
    store, fake = MemoryStore(), FakeProviders(1)
    store.cancelled = True
    with pytest.raises(Cancelled):
        await pipeline(store, fake).run({'id':str(uuid4()), 'topic':'Test topic', 'education_level':'class_9_10'})
    assert not any(fake.calls.values())


@pytest.mark.asyncio
async def test_failed_stage_can_resume_from_successful_checkpoint():
    store = MemoryStore()
    worker = pipeline(store, FakeProviders(1))
    calls = 0
    async def operation():
        nonlocal calls
        calls += 1
        if calls == 1: raise httpx.ReadTimeout('test')
        return {'done':True}
    with pytest.raises(httpx.ReadTimeout): await worker.cached('stage', {}, operation)
    assert await worker.cached('stage', {}, operation) == {'done':True}
    await worker.cached('stage', {}, operation)
    assert calls == 2


@pytest.mark.parametrize('count,seconds', [(1,1),(15,60),(100,3600)])
def test_script_contract_has_no_duration_or_scene_ceiling(count, seconds):
    script = valid_response()
    script['scenes'] = [{**deepcopy(script['scenes'][0]), 'scene_number':i+1, 'duration_seconds':seconds} for i in range(count)]
    script['estimated_duration_seconds'] = count * seconds
    assert len(GeneratedScript.model_validate(script).scenes) == count


def test_coverage_rejects_keyword_only_or_invented_proof():
    script = valid_response()
    verification = verified(script)
    batch = AssessmentBatch.model_validate({'assessments':[{'objective_id':'o0','status':'covered','reason':'Keyword is present in title','scene_number':1,'teaching_excerpt':'Concept 0','claim_ids':['c1']}]})
    result = validate_assessments(Subtopic.model_validate(subtopic(0)), script, verification, batch)
    assert not result['complete']
    assert result['assessments'][0]['status']=='partial'


def test_semantic_coverage_accepts_aligned_verified_teaching_span():
    script = valid_response()
    batch = AssessmentBatch.model_validate({'assessments':[{'objective_id':'o0','status':'covered','reason':'Mechanism is explained step by step','scene_number':1,'teaching_excerpt':script['scenes'][0]['narration'],'claim_ids':['c1']}]})
    assert validate_assessments(Subtopic.model_validate(subtopic(0)), script, verified(script), batch)['complete']
    batch.assessments = []
    with pytest.raises(ValueError, match='every objective'):
        validate_assessments(Subtopic.model_validate(subtopic(0)), script, verified(script), batch)


def test_missing_subtopic_is_not_complete():
    report = coverage_report({'subtopics':[subtopic(0)]}, [])
    assert report['missing_subtopics']==['s0'] and not report['complete']


def test_narration_extraction_omissions_and_unsupported_claims_fail_closed():
    script = valid_response()
    report = verified(script)
    require_verified_narration(script, report)
    report['claims'][0]['claim_text'] = 'पौधे'
    with pytest.raises(NeedsReview, match='unverified narration'):
        require_verified_narration(script, report)
    report['status'] = 'passed_with_removals'
    with pytest.raises(NeedsReview, match='Unsupported'):
        require_verified_narration(script, report)


def test_long_hindi_chunking_and_timeline_cover_all_text():
    text = 'पौधे प्रकाश की सहायता से भोजन बनाते हैं। ' * 10000
    chunks = split_text(text)
    assert len(chunks)>100 and max(map(len,chunks))<=2500
    assert ' '.join(chunks)== ' '.join(text.split())
    scenes = [{'narration':chunk} for chunk in chunks]
    durations = [len(chunk)/10 for chunk in chunks]
    cues = build_subtitle_cues(scenes, durations)
    assert abs(cues[-1]['end_seconds']-sum(durations))<0.001
    assert ' '.join(c['text'] for c in cues)==' '.join(text.split())


@pytest.mark.asyncio
@pytest.mark.parametrize('output', ['2.56','9001.125'])
async def test_audio_duration_is_measured_not_estimated(monkeypatch, output):
    service = VideoAssemblyService()
    async def run(*args):
        assert args[0]=='ffprobe'
        return output
    monkeypatch.setattr(service, '_run', run)
    assert await service._media_duration(Path('audio.wav')) == float(output)


@pytest.mark.asyncio
@pytest.mark.parametrize('output', ['nan','inf','0','-2','invalid'])
async def test_invalid_audio_durations_rejected(monkeypatch, output):
    service = VideoAssemblyService()
    async def run(*args): return output
    monkeypatch.setattr(service, '_run', run)
    with pytest.raises(RuntimeError): await service._media_duration(Path('audio.wav'))


def test_plan_duplicate_ids_rejected():
    with pytest.raises(ValueError, match='unique'):
        TopicPlan.model_validate({'topic':'Test', 'education_level':'graduation', 'scope':'Complete scope of test', 'subtopics':[subtopic(0),subtopic(0)]})


def test_pdf_contains_complete_multpage_notes(tmp_path):
    font = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
    if not Path(font).exists(): pytest.skip('System test font unavailable')
    destination = tmp_path / 'notes.pdf'
    write_pdf('Complete verified educational content.\n\n' * 300, destination, font_path=font, latin_font_path=font)
    content = destination.read_bytes()
    assert content.startswith(b'%PDF-') and content.count(b'/Type /Page')>2


def test_hindi_pdf_shaping_and_full_notes(tmp_path):
    font = os.getenv('PDF_DEVANAGARI_FONT', '/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf')
    latin = os.getenv('PDF_LATIN_FONT', '/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf')
    if not Path(font).exists() or not Path(latin).exists(): pytest.skip('Noto fonts not installed')
    script = valid_response()
    text = full_notes(script)
    for scene in script['scenes']: assert scene['narration'] in text
    path = tmp_path / 'hindi.pdf'
    write_pdf(text, path)
    assert path.read_bytes().startswith(b'%PDF-')


def test_runtime_and_compatibility_prompts_are_identical():
    root = Path(__file__).resolve().parents[2]
    for prompt in (root/'prompts').glob('*.txt'):
        assert prompt.read_text(encoding="utf-8")==(root/'backend'/'prompts'/prompt.name).read_text(encoding="utf-8")


def test_pdf_missing_glyph_fails_instead_of_silently_losing_content(tmp_path):
    font = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
    if not Path(font).exists(): pytest.skip('System test font unavailable')
    with pytest.raises(RuntimeError, match='lack required glyphs'):
        write_pdf('Missing glyph: \U0010ffff', tmp_path/'broken.pdf', font_path=font, latin_font_path=font)


@pytest.mark.asyncio
async def test_final_artifact_requires_both_audio_and_video(monkeypatch):
    service = VideoAssemblyService()
    async def probe(*args): return '{"streams":[{"codec_type":"video"}]}'
    monkeypatch.setattr(service, '_run', probe)
    with pytest.raises(RuntimeError, match='audio and video'):
        await service._validate_av_streams(Path('silent.mp4'))
