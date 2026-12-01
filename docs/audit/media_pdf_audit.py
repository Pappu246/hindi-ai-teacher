"""Local-only synthetic media/PDF probes; no providers, DB or Storage calls.

Requires ignored audit tooling described in release-readiness-audit.md.
The generated MP4 is a black 160x90/1fps video with a sine tone, NOT a lesson.
"""
from __future__ import annotations
import asyncio
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'backend'))
from app.services.notes import write_pdf
from app.services.video import VideoAssemblyService,build_subtitle_cues,cues_to_srt


def main():
    import pymupdf
    import fpdf
    import uharfbuzz
    artifact=ROOT/'.cache/audit';artifact.mkdir(parents=True,exist_ok=True)
    text='AUDIT FIXTURE ONLY — NOT A GENERATED LESSON\n\nहिंदी और English तकनीकी शब्दों का PDF परीक्षण।'
    pdf=artifact/'pdf-loss-with-header.pdf'
    write_pdf(text,pdf)
    doc=pymupdf.open(pdf)
    extracted=''.join(p.get_text() for p in doc)
    doc[0].get_pixmap(matrix=pymupdf.Matrix(1.2,1.2)).save(str(artifact/'pdf-loss-with-header.png'))
    pdf_result={'id':'R10-pdf-hindi-content-loss','status':'FAIL' if 'और' not in extracted else 'PASS','source':text,'extracted':extracted,'fpdf2_version':fpdf.__version__,'uharfbuzz_version':uharfbuzz.__version__,'notes':'Production write_pdf with Latin header followed by Hindi/English paragraph. Multi-paragraph loss also verified by raster inspection; extraction alone is not sufficient to assess shaping.'}
    (ROOT/'docs/audit/pdf-evidence.json').write_text(json.dumps(pdf_result,ensure_ascii=False,indent=2)+'\n')
    video=artifact/'synthetic-60min.mp4'
    command=['ffmpeg','-v','error','-y','-f','lavfi','-i','color=c=black:s=160x90:r=1','-f','lavfi','-i','sine=frequency=440:sample_rate=8000','-t','3600','-c:v','libx264','-preset','ultrafast','-c:a','aac','-b:a','8k',str(video)]
    started=time.perf_counter();subprocess.run(command,check=True,timeout=180)
    wall=time.perf_counter()-started
    peak=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    info=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration,size','-show_entries','stream=codec_type,width,height','-of','json',str(video)],text=True))
    subprocess.run(['ffmpeg','-v','error','-i',str(video),'-f','null','-'],check=True,timeout=180)
    async def gates():
        service=VideoAssemblyService()
        measured=await service._media_duration(video)
        await service._validate_av_streams(video)
        return measured
    duration=asyncio.run(gates())
    scenes=[{'narration':f'यह synthetic caption {i} है। अगला वाक्य।'} for i in range(120)]
    cues=build_subtitle_cues(scenes,[30.0]*120)
    srt=cues_to_srt(cues)
    assert cues[-1]['end_seconds']==3600
    assert len(cues)==240 and '01:00:00,000' in srt
    (artifact/'synthetic-60min.srt').write_text(srt)
    result={'synthetic_media_only':True,'status':'PASS','command':command,'ffprobe':info,'production_measured_seconds':duration,'decode_full_file':'PASS','wall_seconds_encode':round(wall,3),'peak_child_rss_kib_linux':peak,'subtitle_cues':len(cues),'subtitle_final_seconds':cues[-1]['end_seconds'],'limitations':'160x90 at 1fps, black video, sine tone. NOT 1080p Remotion load, TTS continuity, Hindi speech, chunk-boundary quality, actual storage upload or worker-restart validation.'}
    (ROOT/'docs/audit/media-evidence.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'pdf':pdf_result,'media':result},ensure_ascii=False,indent=2))
    return 1 if pdf_result['status']=='FAIL' else 0


if __name__=='__main__':raise SystemExit(main())
