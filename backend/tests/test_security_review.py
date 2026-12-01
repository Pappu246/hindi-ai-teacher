"""Local security regressions. Not a live Supabase/RLS penetration test."""
from uuid import uuid4
import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from app.main import app
from app.services.storage import create_signed_storage_url
from tests.test_recovery_and_delivery import api_client


@pytest.mark.parametrize('method, endpoint', [('POST', '/api/topics'), ('GET', '/api/topics/{id}/status'),
    ('GET', '/api/topics/{id}/video'), ('GET', '/api/topics/{id}/notes'), ('GET', '/api/topics/{id}/quiz'),
    ('POST', '/api/topics/{id}/cancel'), ('POST', '/api/topics/{id}/resume')])
def test_every_topic_endpoint_requires_bearer(method, endpoint):
    response = TestClient(app).request(method, endpoint.format(id=uuid4()),
        json={'topic': 'Physics', 'education_level': 'graduation'} if endpoint == '/api/topics' else None)
    assert response.status_code == 401


@pytest.mark.parametrize('method, resource', [('GET', 'status'), ('GET', 'video'), ('GET', 'notes'),
                                             ('GET', 'quiz'), ('POST', 'cancel'), ('POST', 'resume')])
def test_all_existing_job_routes_enforce_ownership(api_client, method, resource):
    client, _ = api_client
    assert client.request(method, f'/api/topics/{uuid4()}/{resource}').status_code == 404


@pytest.mark.asyncio
@pytest.mark.parametrize('path', ['../private', '/outside/video/file.mp4', 'other-job/video/file.mp4',
                                 'job/video/../../notes/file.pdf', 'job/video/%2e%2e/file.mp4',
                                 'job/video/file.mp4?token=untrusted', 'job/notes/file.pdf'])
async def test_service_role_signer_rejects_unscoped_or_unsafe_paths_before_network(monkeypatch, path):
    def unexpected(*args, **kwargs): raise AssertionError('Unsafe path reached network')
    monkeypatch.setattr('app.services.storage.httpx.AsyncClient', unexpected)
    with pytest.raises(HTTPException) as caught:
        await create_signed_storage_url(path, job_id='job', kind='video')
    assert caught.value.status_code == 502


@pytest.mark.asyncio
async def test_service_role_signer_accepts_only_valid_job_artifact(monkeypatch):
    from app.core.config import Settings
    from app.services import storage
    settings = Settings(supabase_url='https://storage.invalid', supabase_service_role_key='fixture-only')
    monkeypatch.setattr(storage, 'get_settings', lambda: settings)
    async def handler(request):
        assert request.url.path == '/storage/v1/object/sign/generated-media/job/video/final.mp4'
        assert request.headers['Authorization'] == 'Bearer fixture-only'
        return httpx.Response(200, json={'signedURL': '/object/sign/generated-media/job/video/final.mp4?token=fixture'})
    client_class = httpx.AsyncClient
    monkeypatch.setattr(storage.httpx, 'AsyncClient', lambda **kwargs:
                        client_class(transport=httpx.MockTransport(handler), **kwargs))
    url = await create_signed_storage_url('job/video/final.mp4', job_id='job', kind='video')
    assert url == 'https://storage.invalid/storage/v1/object/sign/generated-media/job/video/final.mp4?token=fixture'
