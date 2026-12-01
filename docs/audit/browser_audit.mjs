// Audit-only browser fixture. ALL auth sessions/API responses below are synthetic.
// Requires running the unmodified Next dev app with audit public Supabase placeholders.
import assert from 'node:assert/strict';
import {readFile,writeFile} from 'node:fs/promises';
import path from 'node:path';
import {chromium} from '../../.cache/audit-tools/node_modules/playwright-core/index.mjs';
const root=process.cwd();
const browser=await chromium.launch({executablePath:'/tmp/chromium',headless:true,args:['--no-sandbox','--disable-dev-shm-usage'],env:{...process.env,LD_LIBRARY_PATH:'/tmp/al2023/lib',FONTCONFIG_FILE:path.join(root,'.cache/audit/fonts.conf')}});
const context=await browser.newContext({viewport:{width:1280,height:900}});
const now=Math.floor(Date.now()/1000), id='b21f93bc-6eb0-4ad1-8146-2084a6a3c0df';
const encode=value=>Buffer.from(JSON.stringify(value)).toString('base64url');
const token=[encode({alg:'HS256',typ:'JWT'}),encode({sub:id,role:'authenticated',exp:now+3600,iat:now}), 'synthetic-audit-signature'].join('.');
const session={access_token:token,refresh_token:'audit-placeholder',expires_at:now+3600,expires_in:3600,token_type:'bearer',user:{id,email:'audit@example.invalid',aud:'authenticated',role:'authenticated',app_metadata:{},user_metadata:{},created_at:new Date().toISOString()}};
await context.addCookies([{name:'sb-audit-auth-token',value:'base64-'+Buffer.from(JSON.stringify(session)).toString('base64url'),domain:'localhost',path:'/'}]);
const page=await context.newPage();
const errors=[]; page.on('pageerror',e=>errors.push(String(e)));
const observations=[];
let mode='normal', polls=0, actionState='queued';
const base={id,topic:'DBMS Normalization',education_level:'graduation',language_mode:'hi-en',created_at:new Date().toISOString(),updated_at:new Date().toISOString()};
await context.route('**/*',async route=>{
 const url=new URL(route.request().url());
 if(url.hostname==='audit.supabase.co') return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(session.user)});
 if(url.pathname==='/audit/control.mp4')return route.fulfill({status:200,contentType:'video/mp4',body:await readFile('.cache/audit/control-render.mp4')});
 if(url.pathname==='/audit/notes.pdf')return route.fulfill({status:200,contentType:'application/pdf',body:await readFile('.cache/audit/notes.pdf')});
 if(url.pathname==='/audit/captions.vtt')return route.fulfill({status:200,headers:{'Access-Control-Allow-Origin':'*'},contentType:'text/vtt',body:'WEBVTT\n\n00:00:00.000 --> 00:00:02.000\nयह synthetic audit fixture है।\n'});
 if(url.pathname.startsWith('/api/topics')){
  const resource=url.pathname.split('/').at(-1); let data;
  if(route.request().method()==='POST' && resource==='topics') {polls=0;data={...base,status:'queued'};}
  else if(resource==='cancel') {actionState='cancelled';data={cancellation_requested:true};}
  else if(resource==='resume') {actionState='queued';data={status:'queued'};}
  else if(resource==='status'){
   const status=mode==='normal'?['queued','researching','verifying','rendering','completed'][Math.min(polls++,4)]:mode==='failure'?'failed':actionState;
   data={...base,status,error_message:status==='failed'?'Audit fixture stage interrupted':null,duration_seconds:status==='completed'?2.005:null,progress:{total_subtopics:11,completed_subtopics:status==='completed'?11:4,estimated_duration_seconds:3300,rendered_scenes:status==='rendering'?6:undefined,total_scenes:11},coverage_report:status==='completed'?{complete:true,render_validated:true,total_subtopics:11,covered_subtopics:Array.from({length:11},(_,i)=>`s${i+1}`),missing_subtopics:[],partially_covered_subtopics:[],citation_coverage:1}:null,citations:status==='completed'?[{source_id:'fixture',title:'Fixture source, not retrieved research',url:'https://example.edu/audit'}]:[]};
  }else if(resource==='video')data={video_url:'/audit/control.mp4',subtitles_url:'http://127.0.0.1:8000/audit/captions.vtt'};
  else if(resource==='notes')data={notes:'AUDIT FIXTURE ONLY. Not a generated lesson. हिंदी notes परीक्षण।',pdf_notes_url:'/audit/notes.pdf'};
  else if(resource==='quiz')data={questions:[1,2,3].map(i=>({question:`Audit revision question ${i}?`,answer:'Fixture answer only',explanation:'Not evaluated teaching content.'}))};
  else throw new Error('Unexpected audit API route '+url.pathname);
  return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(data)});
 }
 if(url.hostname!=='localhost' && url.hostname!=='127.0.0.1')return route.abort();
 return route.continue();
});
try{
 await page.goto('http://localhost:3000');
 await page.locator('#topic').fill('DBMS Normalization');
 await page.locator('#level').selectOption('graduation');
 const submit=page.getByRole('button',{name:'पूरा lesson बनाओ'});
 await submit.waitFor();
 await page.waitForFunction(()=>!Array.from(document.querySelectorAll('button')).find(e=>e.textContent==='पूरा lesson बनाओ')?.disabled);
 await submit.click();
 await page.waitForFunction(()=>document.body.innerText.includes('स्थिति: queued'));
 assert(!(await page.locator('body').innerText()).includes('100%'));
 observations.push({check:'Submission and no premature 100%',status:'PASS',boundary:'Synthetic cookie/auth and mocked job API'});
 await page.waitForFunction(()=>document.body.innerText.includes('100%'),{},{timeout:30000});
 await page.locator('video').waitFor();
 await page.waitForFunction(()=>document.querySelector('video').readyState>=1);
 const playback=await page.locator('video').evaluate(async video=>{await video.play();return {readyState:video.readyState,paused:video.paused,duration:video.duration,crossOrigin:video.crossOrigin};});
 assert(!playback.paused);
 await page.waitForFunction(()=>document.querySelector('track').readyState===2 || document.querySelector('track').readyState===3);
 const track=await page.locator('track').evaluate(track=>({readyState:track.readyState,src:track.src}));
 observations.push({check:'Synthetic control video playback',status:'PASS',observed:playback,boundary:'Real browser and actual 2s control MP4, no Sarvam voice or generated lesson'});
 observations.push({check:'R09 cross-origin Hindi WebVTT',status:track.readyState===2?'PASS':'FAIL',observed:track,boundary:'Player from current checkout; cross-origin VTT fixture provides Access-Control-Allow-Origin: *. Burned-in captions are a separate feature.'});
 assert.equal(await page.locator('details').count(),3);
 assert.equal(await page.getByRole('link',{name:'Fixture source, not retrieved research'}).getAttribute('href'),'https://example.edu/audit');
 // APIRequestContext does not share browser routing, so inspect browser fetch through intercepted routes.
 const pdfHeader=await page.evaluate(async()=>{const data=new Uint8Array(await(await fetch('/audit/notes.pdf')).arrayBuffer());return String.fromCharCode(...data.slice(0,5));});
 assert.equal(pdfHeader,'%PDF-');
 observations.push({check:'Three questions, citation href, notes and PDF signature',status:'PASS',boundary:'Mocked delivery endpoints and local synthetic PDF; real signed URLs/source access NOT TESTED'});
 await page.setViewportSize({width:390,height:844});
 const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth);
 assert(!overflow);
 await page.screenshot({path:'.cache/audit/ui-mobile.png',fullPage:true});
 observations.push({check:'390px responsive width',status:'PASS',observed:{horizontal_overflow:overflow}});
 mode='actions'; await page.goto('http://localhost:3000');
 await page.locator('#topic').fill('DBMS Normalization');await page.getByRole('button',{name:'पूरा lesson बनाओ'}).click();
 await page.getByRole('button',{name:'Cancel processing'}).click();
 await page.waitForFunction(()=>document.body.innerText.includes('स्थिति: cancelled'));
 await page.getByRole('button',{name:'Resume interrupted job'}).click();
 await page.waitForFunction(()=>document.body.innerText.includes('स्थिति: queued'));
 observations.push({check:'Cancel/resume UI',status:'PASS',boundary:'Mocked owner API actions only; actual worker cancellation/restart NOT TESTED'});
 mode='failure';await page.goto(`http://localhost:3000/?job=${id}`);
 await page.getByText('Audit fixture stage interrupted').waitFor();
 observations.push({check:'Failure display and job permalink',status:'PASS',boundary:'Mocked status; no real provider failure'});
}finally{
 await writeFile(process.env.AUDIT_OUTPUT || 'docs/audit/browser-evidence.json',JSON.stringify({fixture_only:true,observations,page_errors:errors},null,2)+'\n');
 console.log(JSON.stringify({observations,page_errors:errors},null,2));
 await browser.close();
}

if(observations.some(item=>item.status==='FAIL')) process.exitCode=1;
