// Runs the unmodified product renderer with a usable configured Chromium.
// No provider-generated media. Network fallback, if attempted by the product, is not bypassed.
import {spawnSync} from 'node:child_process';
import {writeFile,mkdir} from 'node:fs/promises';
import path from 'node:path';
const root=process.cwd();
const env={...process.env,CHROME_BIN:'/tmp/chromium',LD_LIBRARY_PATH:'/tmp/al2023/lib',FONTCONFIG_FILE:path.join(root,'.cache/audit/fonts.conf')};
const version=spawnSync('/tmp/chromium',['--version'],{env,encoding:'utf8'});
if(version.status!==0)throw new Error('Audit prerequisite: local Chromium is not usable');
const publicDir=path.join(root,'backend/video_renderer/public/audit-fixtures');await mkdir(publicDir,{recursive:true});
const samples=44100,header=Buffer.alloc(44),pcm=Buffer.alloc(samples*2);
header.write('RIFF',0);header.writeUInt32LE(36+pcm.length,4);header.write('WAVEfmt ',8);header.writeUInt32LE(16,16);header.writeUInt16LE(1,20);header.writeUInt16LE(1,22);header.writeUInt32LE(22050,24);header.writeUInt32LE(44100,28);header.writeUInt16LE(2,32);header.writeUInt16LE(16,34);header.write('data',36);header.writeUInt32LE(pcm.length,40);
for(let i=0;i<samples;i++)pcm.writeInt16LE(Math.round(2000*Math.sin(2*Math.PI*440*i/22050)),i*2);
await writeFile(path.join(publicDir,'tone.wav'),Buffer.concat([header,pcm]));
const props={fps:30,transitionFrames:12,scenes:[{sceneNumber:1,title:'AUDIT — Not a generated lesson',onScreenText:['DBMS Normalization','यह synthetic audit fixture है।'],visualDescription:'Test slide only; no provider-backed explanation.',audioSrc:'audit-fixtures/tone.wav',durationInFrames:60}],subtitles:[{startFrame:0,endFrame:60,text:'यह केवल तकनीकी परीक्षण है।'}]};
const propsPath=path.join(root,'.cache/audit/render-props.json');await writeFile(propsPath,JSON.stringify(props));
const entrypoint=process.env.AUDIT_RENDER_ENTRY || 'render.mjs';
const result=spawnSync('node',[entrypoint,propsPath,path.join(root,'.cache/audit/short-render.mp4')],{cwd:path.join(root,'backend/video_renderer'),env,encoding:'utf8',timeout:60000,maxBuffer:1024*1024});
const downloadAttempted=/Downloading (?:Chrome Headless Shell|from:)|Could not download Chrome/.test(result.stdout+result.stderr);
const evidence={id:'R01-renderer-browser-selection',status:downloadAttempted || result.status!==0?'FAIL':'PASS',usable_configured_browser:version.stdout.trim(),product_exit_code:result.status,configured_CHROME_BIN:'/tmp/chromium',download_attempted:downloadAttempted,stdout:result.stdout,stderr:result.stderr,entrypoint,boundary:'Actual renderer entrypoint from the indicated checkout or control file, configured local Chromium and synthetic tone/slide. Not provider-backed educational generation. Failure if configured-browser operation attempts a Chrome download.'};
await writeFile(process.env.AUDIT_OUTPUT || 'docs/audit/renderer-evidence.json',JSON.stringify(evidence,null,2)+'\n');
console.log(JSON.stringify(evidence,null,2));
if(evidence.status==='FAIL')process.exitCode=1;
