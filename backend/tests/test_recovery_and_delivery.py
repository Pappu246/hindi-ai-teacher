"""Mocked media, worker and HTTP integration. Does not produce a playable video."""
import base64
import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4
import httpx
import pytest
from celery.exceptions import Retry
from fastapi.testclient import TestClient
from app.core.config import Settings
from app.services.tts import SarvamTTSService
from app.services.video import VideoAssemblyService
from app.tasks import pipeline as tasks
from app.main import app
from app.core.database import get_db_pool
from app.api.dependencies import get_current_user
from tests.test_tts import wav_bytes
from tests.test_content import valid_response
from tests.test_dynamic_pipeline import MemoryStore, pipeline, FakeProviders


@pytest.mark.asyncio
async def test_tts_failed_chunk_resumes_without_resynthesizing_paid_chunks():
    count = 0
    audio = wav_bytes()
    async def handler(request):
        nonlocal count
        if request.url.host == 'api.sarvam.ai':
            count += 1
            if count == 2: raise httpx.ReadTimeout('transient')
            return httpx.Response(200, json={'audios':[base64.b64encode(audio).decode()]})
        return httpx.Response(200, json={})
    settings = Settings(sarvam_api_key='test', supabase_url='https://storage.example', supabase_service_role_key='test')
    service = SarvamTTSService(settings, transport=httpx.MockTransport(handler))
    store = MemoryStore()
    checkpoint = pipeline(store, FakeProviders(1))
    job_id = str(uuid4())
    script = {'scenes':[{'narration':'भारत में शिक्षा। ' * 500}]}
    with pytest.raises(httpx.ReadTimeout): await service.synthesize_script(job_id, script, checkpoint=checkpoint)
    assets = await service.synthesize_script(job_id, script, checkpoint=checkpoint)
    assert count == len(assets) + 1
    assert len(assets) > 1
    await service.synthesize_script(job_id, script, checkpoint=checkpoint)
    assert count == len(assets) + 1


@pytest.mark.asyncio
@pytest.mark.parametrize('damage', ['missing', 'corrupt', '403', '429', '503'])
async def test_mocked_scene_render_resume_and_subtitle_contract(monkeypatch, damage):
    objects = {}
    job = str(uuid4())
    settings = Settings(supabase_url='https://storage.example', supabase_service_role_key='test', supabase_db_url='postgres://test')
    async def handler(request):
        key = request.url.path.split('/generated-media/')[1]
        if request.method=='POST':
            objects[key] = await request.aread()
            return httpx.Response(200, json={})
        value = objects.get(key)
        if isinstance(value, int): return httpx.Response(value)
        if value is None: return httpx.Response(404)
        return httpx.Response(200, content=value)
    service = VideoAssemblyService(settings, transport=httpx.MockTransport(handler))
    rendered = []
    async def render(props_path, output):
        props = json.loads(props_path.read_text(encoding="utf-8"))
        assert props['subtitles'][0]['startFrame']==0
        assert props['subtitles'][-1]['endFrame']==props['scenes'][0]['durationInFrames']
        rendered.append(props['scenes'][0]['sceneNumber'])
        output.write_bytes(b'MOCK render, not video')
    async def run(*args, **kwargs):
        if args[-1] != '-':
            Path(args[-1]).write_bytes(b'MOCK concat, not video')
        return ''
    async def measure(path): return 4.0 if path.name=='final.mp4' else 2.0
    async def finish(source, output, music, duration): output.write_bytes(b'MOCK final, not video')
    monkeypatch.setattr(service, '_render_remotion', render)
    monkeypatch.setattr(service, '_run', run)
    monkeypatch.setattr(service, '_media_duration', measure)
    monkeypatch.setattr(service, '_finish_with_ffmpeg', finish)
    async def validate(path):
        if path.read_bytes() == b'corrupt': raise RuntimeError('Invalid media')
    monkeypatch.setattr(service, '_validate_av_streams', validate)
    script = valid_response()
    script['scenes'] = script['scenes'][:2]
    audio = []
    for n in [1,2]:
        path = f'{job}/audio/scene-{n}.wav'
        objects[path] = b'MOCK audio'
        audio.append({'scene_number':n,'part_number':1,'storage_path':path})
    class RepairStore(MemoryStore):
        async def replace(self, key, value): await self.put(key, value)
    checkpoint = pipeline(RepairStore(), FakeProviders(1))
    result = await service.assemble_and_store(job, script, audio, checkpoint=checkpoint)
    assert result['status']=='rendered'  # never completed before coverage/PDF gates
    assert result['rendered_scene_numbers']==[1,2]
    assert objects[result['subtitles_vtt_path']].startswith(b'WEBVTT')
    assert '00:00:04,000' in objects[result['subtitles_path']].decode()
    await service.assemble_and_store(job, script, audio, checkpoint=checkpoint)
    assert rendered==[1,2]
    key = next(key for key in objects if '/video/chunk-1-' in key)
    if damage == 'missing': del objects[key]
    elif damage == 'corrupt': objects[key] = b'corrupt'
    else: objects[key] = int(damage)
    if damage.isdigit():
        with pytest.raises(httpx.HTTPStatusError):
            await service.assemble_and_store(job, script, audio, checkpoint=checkpoint)
        assert rendered == [1, 2]  # no paid re-render on auth/outage errors
    else:
        await service.assemble_and_store(job, script, audio, checkpoint=checkpoint)
        assert rendered == [1, 2, 1]  # only damaged scene regenerated
        await service.assemble_and_store(job, script, audio, checkpoint=checkpoint)
        assert rendered == [1, 2, 1]  # repaired checkpoint reusable


@pytest.mark.asyncio
async def test_worker_duplicate_session_lock_prevents_execution(monkeypatch):
    class Connection:
        closed = False
        async def fetchval(self, *args): return False
        async def close(self): self.closed = True
    connection = Connection()
    async def connect(*args, **kwargs): return connection
    monkeypatch.setattr(tasks.asyncpg, 'connect', connect)
    assert await tasks.execute(str(uuid4()))=={'status':'already_running'}
    assert connection.closed


def test_celery_retries_wrapped_transient_provider_errors(monkeypatch):
    async def execute(job_id):
        try: raise httpx.ReadTimeout('mock timeout')
        except httpx.ReadTimeout as exc: raise RuntimeError('provider wrapper') from exc
    delays = []
    def retry(**kwargs):
        delays.append(kwargs['countdown'])
        raise Retry('test retry')
    monkeypatch.setattr(tasks, 'execute', execute)
    monkeypatch.setattr(tasks.generate_topic, 'retry', retry)
    with pytest.raises(Retry): tasks.generate_topic.run(str(uuid4()))
    assert delays==[30]


def test_celery_does_not_retry_permanent_provider_error(monkeypatch):
    failed = []
    async def execute(job_id): raise ValueError('invalid configuration')
    async def mark_failed(job_id): failed.append(job_id)
    monkeypatch.setattr(tasks, 'execute', execute)
    monkeypatch.setattr(tasks, 'mark_failed', mark_failed)
    job = str(uuid4())
    with pytest.raises(ValueError): tasks.generate_topic.run(job)
    assert failed==[job]


@pytest.fixture
def api_client():
    now = datetime.now(timezone.utc)
    job = {'id':uuid4(),'topic':'Test topic','education_level':'graduation','language_mode':'hi-en',
        'status':'verifying','created_at':now,'updated_at':now,'error_message':None,
        'notes':None,'revision_questions':'[]','video_path':None,'subtitles_path':None,
        'pdf_notes_path':None,'subtitles_vtt_path':None,'script':None,'topic_plan':None,
        'coverage_report':None,'duration_seconds':None,'progress':json.dumps({'total_subtopics':20,'completed_subtopics':7})}
    class Pool:
        async def fetchrow(self, sql, *args):
            assert args[-1]=='student-id'
            return job if args[0]==job['id'] else None
    app.dependency_overrides[get_current_user] = lambda:{'id':'student-id'}
    app.dependency_overrides[get_db_pool] = lambda:Pool()
    yield TestClient(app), job
    app.dependency_overrides.clear()


def test_status_returns_persisted_progress_not_synthetic_completion(api_client):
    client, job = api_client
    response = client.get(f"/api/topics/{job['id']}/status")
    assert response.status_code==200
    assert response.json()['progress']['completed_subtopics']==7
    assert response.json()['duration_seconds'] is None
    assert client.get(f"/api/topics/{job['id']}/video").status_code==409


def test_topic_artifact_access_requires_ownership(api_client):
    client, _ = api_client
    assert client.get(f'/api/topics/{uuid4()}/status').status_code==404
