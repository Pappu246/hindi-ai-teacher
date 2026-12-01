// Audit-only control: explicitly select a known local browser. NOT the product entry point.
import path from 'node:path';
import {readFile} from 'node:fs/promises';
import chromium from '../../.cache/audit-tools/node_modules/@sparticuz/chromium/build/index.js';
import {bundle} from '../../backend/video_renderer/node_modules/@remotion/bundler/dist/index.js';
import {selectComposition,renderMedia} from '../../backend/video_renderer/node_modules/@remotion/renderer/dist/index.js';
process.env.FONTCONFIG_FILE=path.resolve('.cache/audit/fonts.conf');
const root=path.resolve('backend/video_renderer');
const inputProps=JSON.parse(await readFile('.cache/audit/render-props.json','utf8'));
const serveUrl=await bundle({entryPoint:path.join(root,'src/index.tsx'),publicDir:path.join(root,'public')});
const composition=await selectComposition({serveUrl,id:'HindiExplainer',inputProps,browserExecutable:'/tmp/chromium'});
await renderMedia({composition,serveUrl,inputProps,browserExecutable:'/tmp/chromium',codec:'h264',audioCodec:'aac',pixelFormat:'yuv420p',outputLocation:path.resolve('.cache/audit/control-render.mp4'),concurrency:2});
console.log('CONTROL RENDER ONLY: synthetic tone, no teaching narration; product entry point not changed');
