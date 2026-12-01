"""Actual Remotion/FFmpeg recovery with in-memory private-object transport.

NOT live Supabase/Redis, real teaching, or a worker-crash test. Run from repo root
with ffmpeg/ffprobe on PATH, configured CHROME_BIN/fonts, renderer npm ci done.
Requires the synthetic tone from docs/audit/renderer_entrypoint_audit.mjs.
"""
from __future__ import annotations
import asyncio
import json
from pathlib import Path
import sys
from uuid import uuid4
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))
import httpx
from app.core.config import Settings
from app.services.pipeline import Pipeline
from app.services.video import VideoAssemblyService
from tests.test_dynamic_pipeline import MemoryStore


class Store(MemoryStore):
    async def replace(self, key, value): await self.put(key, value)


async def main():
    job = str(uuid4())
    tone = (ROOT / 'backend/video_renderer/public/audit-fixtures/tone.wav').read_bytes()
    objects = {f'{job}/audio/tone.wav': tone}
    requests = []
    async def storage(request):
        key = request.url.path.split('/generated-media/')[1]
        requests.append([request.method, key])
        if request.method == 'POST':
            objects[key] = await request.aread()
            return httpx.Response(200, json={})
        value = objects.get(key)
        return httpx.Response(value if isinstance(value, int) else 404 if value is None else 200,
                              content=value if isinstance(value, bytes) else b'')
    service = VideoAssemblyService(Settings(supabase_url='https://storage.invalid',
        supabase_service_role_key='fixture-placeholder', supabase_db_url='postgres://fixture'),
        transport=httpx.MockTransport(storage))
    renders = []
    actual_render = service._render_remotion
    async def render(props, output):
        renders.append(json.loads(props.read_text())['scenes'][0]['sceneNumber'])
        await actual_render(props, output)
    service._render_remotion = render
    script = {'scenes': [{'scene_number': n, 'title': f'AUDIT FIXTURE {n} - NOT A LESSON',
        'narration': 'यह केवल तकनीकी परीक्षण है।', 'on_screen_text': ['Synthetic tone only'],
        'visual_description': 'Synthetic artifact recovery fixture.'} for n in [1, 2]]}
    audio = [{'scene_number': n, 'part_number': 1, 'storage_path': f'{job}/audio/tone.wav'} for n in [1, 2]]
    worker = Pipeline(Store(), video=service)
    async def run():
        return await worker.cached('video', [script, audio],
            lambda: service.assemble_and_store(job, script, audio, checkpoint=worker),
            validate=lambda value: service.validate_delivery(job, value))
    initial = await run()
    assert renders == [1, 2]
    await run()
    assert renders == [1, 2]
    del objects[initial['video_path']]
    await run()  # missing final must not bypass the chunks or re-render them
    assert renders == [1, 2]
    objects[initial['subtitles_vtt_path']] = b'invalid VTT'
    await run()
    assert renders == [1, 2]
    chunk = next(key for key in objects if '/video/chunk-1-' in key)
    del objects[chunk]
    del objects[initial['video_path']]
    await run()
    assert renders == [1, 2, 1]
    objects[chunk] = b'corrupt MP4'
    del objects[initial['video_path']]
    await run()
    assert renders == [1, 2, 1, 1]
    final = ROOT / '.cache/fixes/resume-final.mp4'
    final.write_bytes(objects[initial['video_path']])
    objects[initial['video_path']] = 403
    try:
        await run()
    except httpx.HTTPStatusError as exc:
        assert exc.response.status_code == 403
    else:
        raise AssertionError('Authorization failure must propagate')
    assert renders == [1, 2, 1, 1]
    evidence = {'status': 'PASS', 'actual_renderer_scene_calls': renders,
        'duration_seconds': initial['duration_seconds'], 'storage_requests': len(requests),
        'checks': ['valid delivery reused', 'missing final reassembled without rerendering',
                   'invalid VTT regenerated without rerendering', 'only missing scene rerendered',
                   'only corrupt scene rerendered', '403 propagated without rerender'],
        'boundary': 'Actual production Remotion/FFmpeg and Pipeline.cached; in-memory object transport and store, synthetic tone/slides, no real lesson or worker restart.'}
    (ROOT / 'docs/audit-fixes/render-recovery-evidence.json').write_text(json.dumps(evidence, indent=2)+'\n')
    print(json.dumps(evidence, indent=2))


if __name__ == '__main__': asyncio.run(main())
