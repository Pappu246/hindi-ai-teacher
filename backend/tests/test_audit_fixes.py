"""Focused audit regressions; fixtures are not provider-backed lesson evidence."""
import os
from pathlib import Path

import httpcore
import httpx
import pytest

from app.services.notes import write_pdf
from app.tasks import pipeline as tasks


@pytest.mark.parametrize('error', [httpcore.ReadTimeout('timeout'), httpcore.ConnectError('disconnect')])
def test_httpx_exception_chain_retains_transient_classification(error):
    try:
        try:
            raise error
        except Exception as cause:
            raise httpx.ReadTimeout('mapped timeout') from cause
    except httpx.ReadTimeout as mapped:
        wrapped = RuntimeError('provider wrapper')
        wrapped.__cause__ = mapped
    assert tasks.is_transient_error(wrapped)


@pytest.mark.parametrize('status, expected', [(400, False), (401, False), (403, False), (404, False),
                                            (408, True), (429, True), (500, True), (503, True)])
def test_status_errors_are_not_all_retriable(status, expected):
    response = httpx.Response(status, request=httpx.Request('GET', 'https://example.test'))
    error = httpx.HTTPStatusError('provider error', request=response.request, response=response)
    # A permanent HTTP response is authoritative even with earlier timeout context.
    error.__context__ = httpx.ReadTimeout('earlier request')
    assert tasks.is_transient_error(error) is expected


def test_retry_exception_cycle_terminates():
    error = ValueError('permanent configuration error')
    error.__cause__ = error
    assert not tasks.is_transient_error(error)


def test_mixed_pdf_after_latin_heading_preserves_every_paragraph(tmp_path):
    import pymupdf
    font = os.getenv('PDF_DEVANAGARI_FONT', '/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf')
    latin = os.getenv('PDF_LATIN_FONT', '/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf')
    if not Path(font).is_file() or not Path(latin).is_file():
        pytest.skip('Noto fonts must be installed for artifact regression')
    paragraphs = ['AUDIT FIXTURE ONLY - NOT A GENERATED LESSON',
                  'हिंदी और English तकनीकी शब्दों का PDF परीक्षण।',
                  'प्रकाश संश्लेषण और database normalization का उदाहरण।'] * 30
    path = tmp_path / 'mixed-hindi.pdf'
    write_pdf('\n\n'.join(paragraphs), path, font_path=font, latin_font_path=latin)
    with pymupdf.open(path) as doc:
        extracted = ''.join(page.get_text() for page in doc)
        # HarfBuzz cluster mapping may emit PDF extraction control characters;
        # do not discard printable characters or accept a bag of keywords.
        extracted = ''.join(c for c in extracted if ord(c) >= 32 or c.isspace())
        normalize = lambda value: ' '.join(value.split())
        assert normalize(extracted) == normalize(' '.join(paragraphs))
        assert len(doc) > 1
        descriptors = [doc.xref_object(i) for i in range(1, doc.xref_length())
                       if '/Type /FontDescriptor' in doc.xref_object(i)]
        assert len(descriptors) >= 2  # Devanagari and Latin, not a vacuous all()
        assert all('FontFile2' in descriptor for descriptor in descriptors)


@pytest.mark.parametrize('greeting', ['नमस्ते! ', 'नमस्कार। ', 'Hello! '])
def test_known_standalone_greeting_does_not_need_factual_citation(greeting):
    from app.services.pipeline import require_verified_narration
    from tests.test_dynamic_pipeline import verified
    script = {'scenes': [{'scene_number': 1, 'narration': 'पौधे प्रकाश से भोजन बनाते हैं।'}]}
    report = verified(script)
    script['scenes'][0]['narration'] = greeting + script['scenes'][0]['narration']
    require_verified_narration(script, report)


@pytest.mark.parametrize('prefix', ['नमस्ते 2 + 2 = 5! ', 'Hello plants eat rocks. ', 'नमस्ते! 2 + 2 = 5. '])
def test_greeting_exemption_never_covers_unverified_facts(prefix):
    from app.services.pipeline import require_verified_narration, NeedsReview
    from tests.test_dynamic_pipeline import verified
    script = {'scenes': [{'scene_number': 1, 'narration': 'पौधे प्रकाश से भोजन बनाते हैं।'}]}
    report = verified(script)
    script['scenes'][0]['narration'] = prefix + script['scenes'][0]['narration']
    with pytest.raises(NeedsReview): require_verified_narration(script, report)


@pytest.mark.asyncio
async def test_invalidated_cache_replaces_only_after_success_and_retains_other_stages():
    from app.services.pipeline import Pipeline
    from tests.test_dynamic_pipeline import MemoryStore
    class Store(MemoryStore):
        async def replace(self, key, value): await self.put(key, value)
    store = Store()
    worker = Pipeline(store)
    calls = []
    async def original(): return {'path': 'gone'}
    async def valid(value): return value['path'] == 'repaired'
    async def failure():
        calls.append('failed')
        raise TimeoutError('temporary outage')
    async def repair():
        calls.append('repaired')
        return {'path': 'repaired'}
    await worker.cached('render/1', 'scene', original)
    await worker.cached('facts', 'script', original)
    snapshot = dict(store.values)
    with pytest.raises(TimeoutError):
        await worker.cached('render/1', 'scene', failure, validate=valid)
    assert store.values == snapshot
    assert await worker.cached('render/1', 'scene', repair, validate=valid) == {'path': 'repaired'}
    assert await worker.cached('render/1', 'scene', failure, validate=valid) == {'path': 'repaired'}
    assert await worker.cached('facts', 'script', failure) == {'path': 'gone'}
    assert calls == ['failed', 'repaired']


@pytest.mark.asyncio
async def test_cancelled_cache_repair_never_replaces_checkpoint():
    from app.services.pipeline import Pipeline, Cancelled
    from tests.test_dynamic_pipeline import MemoryStore
    store = MemoryStore()
    worker = Pipeline(store)
    async def original(): return 'old'
    await worker.cached('render/1', 'scene', original)
    async def invalid(value):
        store.cancelled = True
        return False
    with pytest.raises(Cancelled):
        await worker.cached('render/1', 'scene', original, validate=invalid)
    assert list(store.values.values()) == ['old']


@pytest.mark.parametrize('status, body, expected', [
    (404, {}, True), (400, {'statusCode': '404', 'error': 'not_found'}, True),
    (400, {'statusCode': '403', 'error': 'not_found'}, False),
    (400, {'message': 'Object not found'}, False),
    (403, {'statusCode': '404', 'error': 'not_found'}, False), (500, {}, False),
])
def test_storage_absence_requires_explicit_object_not_found(status, body, expected):
    from app.services.video import _missing_object
    response = httpx.Response(status, json=body, request=httpx.Request('GET', 'https://storage.invalid'))
    error = httpx.HTTPStatusError('storage', request=response.request, response=response)
    assert _missing_object(error) is expected


def test_identical_explanation_cannot_satisfy_distinct_subtopics():
    from app.services.coverage import coverage_report
    from tests.test_dynamic_pipeline import subtopic, verified
    script = {'scenes': [{'scene_number': 1, 'narration': 'A candidate key is a minimal superkey.'}]}
    sections = [{'script': script, 'verification': verified(script),
                 'coverage': {'subtopic_id': f's{i}', 'complete': True, 'assessments': []}} for i in [0, 1]]
    report = coverage_report({'subtopics': [subtopic(0), subtopic(1)]}, sections, [1], 2)
    assert not report['complete']
    assert report['repeated_subtopics'] == ['s0', 's1']


@pytest.mark.asyncio
async def test_repeated_subtopics_block_before_paid_media():
    from app.services.pipeline import NeedsReview
    from tests.test_dynamic_pipeline import FakeProviders, MemoryStore, pipeline
    from uuid import uuid4
    class Repeated(FakeProviders):
        async def generate_script(self, *args, **kwargs):
            script = await super().generate_script(*args, **kwargs)
            script['scenes'][0]['narration'] = 'Identical synthetic teaching fixture.'
            return script
    fake = Repeated(2)
    with pytest.raises(NeedsReview, match='before TTS'):
        await pipeline(MemoryStore(), fake).run({'id': str(uuid4()), 'topic': 'Test', 'education_level': 'graduation'})
    assert fake.calls['tts'] == fake.calls['video'] == 0


@pytest.mark.asyncio
async def test_streamed_storage_not_found_body_survives_response_close(tmp_path):
    from app.core.config import Settings
    from app.services.video import VideoAssemblyService, _missing_object
    class Body(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'{"statusCode":"404","error":"not_found"}'
    async def handler(request): return httpx.Response(400, stream=Body())
    service = VideoAssemblyService(Settings(supabase_url='https://storage.invalid',
                                           supabase_service_role_key='fixture'))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(httpx.HTTPStatusError) as caught:
            await service._download_object(client, 'fixture/video/missing.mp4', tmp_path/'absent.mp4')
    assert _missing_object(caught.value)
    assert not (tmp_path/'absent.mp4').exists()
