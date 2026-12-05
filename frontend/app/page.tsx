'use client';

import { useCallback, useEffect, useState } from 'react';
import { createSupabaseBrowserClient } from '../lib/supabase/client';

type Coverage = { total_subtopics?: number; covered_subtopics?: string[]; partially_covered_subtopics?: string[]; missing_subtopics?: string[]; citation_coverage?: number; complete?: boolean; render_validated?: boolean };
type Job = { id: string; topic: string; education_level: string; status: string; error_message?: string; duration_seconds?: number; citations?: {source_id: string; title: string; url: string}[]; progress?: {total_subtopics?: number; completed_subtopics?: number; current_subtopic?: string; rendered_scenes?: number; total_scenes?: number; scene?: number; part?: number; estimated_duration_seconds?: number; coverage?: Coverage}; coverage_report?: Coverage };
type Artifacts = {video_url: string; subtitles_url?: string; notes?: string; pdf_notes_url?: string; questions: {question: string; answer: string; explanation: string}[]};
const levels = [['class_6_8','Class 6–8'],['class_9_10','Class 9–10'],['class_11_12','Class 11–12'],['graduation','B.Tech / Graduation']];
const stages = [['planning','विषय का दायरा'],['researching','Trusted research'],['drafting','विस्तृत teaching script'],['verifying','Claim-level fact checking'],['tts','Hindi/Hinglish voice'],['rendering','Video rendering'],['validating','Coverage और delivery validation']];
const terminal = ['completed','failed','needs_review','cancelled'];
const duration = (seconds?: number) => seconds ? `${Math.floor(seconds / 60)} मिनट ${Math.round(seconds % 60)} सेकंड` : 'अभी मापी नहीं गई';

export default function Home() {
  const [topic, setTopic] = useState('');
  const [level, setLevel] = useState('class_9_10');
  const [token, setToken] = useState('');
  const [email, setEmail] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [job, setJob] = useState<Job | null>(null);
  const [artifacts, setArtifacts] = useState<Artifacts | null>(null);
  const [deliveryVersion, setDeliveryVersion] = useState(0);

  useEffect(() => {
    try {
      const client = createSupabaseBrowserClient();
      client.auth.getSession().then(({data}) => setToken(data.session?.access_token || ''));
      const {data} = client.auth.onAuthStateChange((_event, session) => setToken(session?.access_token || ''));
      return () => data.subscription.unsubscribe();
    } catch { queueMicrotask(() => setMessage('Supabase configuration और student sign-in जरूरी है। Demo generation नहीं चलाई जाती।')); }
  }, []);

  const api = useCallback(async (path: string, options?: RequestInit) => {
    const response = await fetch(`/api/topics${path}`, {...options, headers: {'Content-Type':'application/json', Authorization:`Bearer ${token}`}});
    let data: any;
    const text = await response.text();
    try { data = text ? JSON.parse(text) : {}; }
    catch { throw new Error(`API error ${response.status}: ${text.slice(0, 200) || 'non-JSON response'}`); }
    if (!response.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : `API error ${response.status}`);
    return data;
  }, [token]);

  useEffect(() => {
    if (!token) return;
    const saved = new URL(window.location.href).searchParams.get('job');
    if (!saved || !/^[0-9a-f-]{36}$/i.test(saved)) return;
    let stopped = false;
    api(`/${saved}/status`).then(data=>{if(!stopped) setJob(data);}).catch(e=>{if(!stopped) setError(String(e));});
    return ()=>{stopped=true;};
  }, [token, api]);

  useEffect(() => {
    if (!job?.id || terminal.includes(job.status) || !token) return;
    let stopped = false;
    const poll = async () => {
      try {
        const data: Job = await api(`/${job.id}/status`);
        if (!stopped) { setJob(data); setError(''); }
      } catch (e) { if (!stopped) setError(String(e)); }
    };
    const timer = setInterval(poll, 3000);
    return () => { stopped = true; clearInterval(timer); };
  }, [job?.id, job?.status, token, api]);

  useEffect(() => {
    if (job?.status !== 'completed') return;
    let stopped = false;
    Promise.all([api(`/${job.id}/video`), api(`/${job.id}/notes`), api(`/${job.id}/quiz`)])
      .then(([video, notes, quiz]) => { if (!stopped) setArtifacts({...video, ...notes, questions: quiz.questions}); })
      .catch(e => { if (!stopped) setError(String(e)); });
    return () => { stopped = true; };
  }, [job?.id, job?.status, api, deliveryVersion]);

  async function generate() {
    setBusy(true); setError(''); setArtifacts(null);
    try {
      const created = await api('', {method:'POST', body:JSON.stringify({topic:topic.trim(), education_level:level, language_mode:'hi-en'})});
      const url = new URL(window.location.href); url.searchParams.set('job',created.id); window.history.replaceState(null,'',url);
      setJob(created);
      setJob(await api(`/${created.id}/status`));
    } catch(e) { setError(String(e)); }
    finally { setBusy(false); }
  }
  async function action(name: string) {
    if (!job) return;
    setBusy(true); setError('');
    try { await api(`/${job.id}/${name}`, {method:'POST'}); setJob(await api(`/${job.id}/status`)); }
    catch(e) { setError(String(e)); }
    finally { setBusy(false); }
  }
  const report = job?.coverage_report || job?.progress?.coverage;
  const running = !!job && !terminal.includes(job.status);
  const panel = 'rounded-2xl border border-slate-200 bg-white p-6 shadow-sm';
  return <main className="min-h-screen bg-slate-50 px-5 py-10 text-slate-900"><div className="mx-auto max-w-6xl space-y-6">
    <header className="rounded-3xl bg-slate-950 p-8 text-white"><p className="text-sm font-bold tracking-widest text-violet-300">HINDI AI TEACHER</p><h1 className="mt-3 text-3xl font-bold sm:text-4xl">पूरा विषय सीखें। अपनी भाषा में।</h1><p className="mt-4 max-w-2xl text-slate-300">Verified research, teacher-style Hindi/Hinglish explanations और complete topic notes. अवधि विषय की जरूरत से तय होगी—न छोटा करने का दबाव, न अनावश्यक विस्तार।</p></header>
    {!token && <section className={panel}><h2 className="text-xl font-bold">Student sign-in</h2><div className="mt-3 flex flex-wrap gap-3"><input aria-label="Email" type="email" value={email} onChange={e=>setEmail(e.target.value)} placeholder="आपका email" className="rounded-lg border p-3"/><button className="rounded-lg bg-violet-700 px-4 text-white" onClick={async()=>{try {const {error} = await createSupabaseBrowserClient().auth.signInWithOtp({email, options:{emailRedirectTo:window.location.origin}}); if(error) throw error; setMessage('Sign-in link आपके email पर भेजा गया है।');} catch(e) {setError(String(e));}}}>Sign-in link भेजें</button></div></section>}
    {message && <p role="status" className="rounded-xl bg-blue-50 p-4">{message}</p>}{error && <p role="alert" className="rounded-xl bg-rose-50 p-4 text-rose-800">{error}</p>}
    <div className="grid gap-6 lg:grid-cols-2"><section className={panel}><h2 className="text-xl font-bold">01 · आप क्या सीखना चाहते हैं?</h2><label className="mt-5 block" htmlFor="topic">Topic</label><input id="topic" className="mt-2 w-full rounded-xl border p-3" value={topic} maxLength={240} onChange={e=>setTopic(e.target.value)} placeholder="जैसे Photosynthesis, Operating Systems"/><label htmlFor="level" className="mt-4 block">Class / education level</label><select id="level" className="mt-2 w-full rounded-xl border p-3" value={level} onChange={e=>setLevel(e.target.value)}>{levels.map(([id,title])=><option key={id} value={id}>{title}</option>)}</select><p className="my-5 text-sm text-slate-600">सभी relevant subtopics, definitions, worked examples, applications और recap. Formulas, derivations और code जहाँ जरूरी हों।</p><button disabled={!token || busy || running || topic.trim().length<2} onClick={generate} className="w-full rounded-xl bg-violet-700 p-4 font-bold text-white disabled:opacity-40">{busy ? 'कृपया प्रतीक्षा करें…' : 'पूरा lesson बनाओ'}</button></section>
    <section className={panel}><h2 className="text-xl font-bold">02 · वास्तविक processing status</h2>{!job ? <p className="mt-6 text-slate-500">अभी कोई job शुरू नहीं हुआ। कोई simulated progress नहीं दिखाई जाती।</p> : <div className="mt-4 space-y-3"><p className="font-semibold">{job.topic} · {levels.find(([id])=>id===job.education_level)?.[1]}</p><p role="status">स्थिति: <strong>{job.status}</strong>{job.status==='completed' ? ' · 100% — सभी delivery gates पूरे हुए' : ''}</p><ul className="grid gap-2 text-sm">{stages.map(([id,label])=><li key={id} className={job.status===id?'font-bold text-violet-700':'text-slate-500'}>{job.status==='completed'?'✓':job.status===id?'●':'○'} {label}</li>)}</ul><p>Subtopics: {job.progress?.completed_subtopics || 0} / {job.progress?.total_subtopics ?? 'पहचान जारी'}</p>{job.progress?.current_subtopic && <p>Current: {job.progress.current_subtopic}</p>}{job.status==='tts' && <p>Audio scene {job.progress?.scene ?? '—'}, chunk {job.progress?.part ?? '—'}</p>}{job.status==='rendering' && <p>Rendered scenes: {job.progress?.rendered_scenes || 0} / {job.progress?.total_scenes ?? '—'}</p>}<p>अनुमानित अवधि: {duration(job.progress?.estimated_duration_seconds)}</p><p>अंतिम मापी गई अवधि: {duration(job.duration_seconds)}</p>{job.error_message && <p className="text-amber-800">{job.error_message}</p>}<button disabled={busy || job.status==='completed'} className="rounded-lg border px-3 py-2 disabled:opacity-40" onClick={()=>action(running?'cancel':'resume')}>{running?'Cancel processing':'Resume interrupted job'}</button></div>}</section></div>
    <section className={panel}><h2 className="text-xl font-bold">03 · Topic coverage</h2>{!report ? <p className="mt-3 text-slate-500">Scope planning और verification के बाद report उपलब्ध होगी।</p> : <div className="mt-3 space-y-2"><p>{report.complete && report.render_validated ? '✓ Final rendered coverage validated' : 'अभी पूरा lesson delivered नहीं हुआ'}</p><p>Identified subtopics: {report.total_subtopics}</p><p>Covered: {report.covered_subtopics?.join(', ') || '—'}</p><p>Partially covered: {report.partially_covered_subtopics?.join(', ') || '—'}</p><p>Missing: {report.missing_subtopics?.join(', ') || '—'}</p><p>Claim citation coverage: {Math.round((report.citation_coverage || 0)*100)}%</p></div>}</section>
    <section className={panel}><h2 className="mb-4 text-xl font-bold">04 · Video और Hindi subtitles</h2>{job?.status==='completed' && <button className="mb-3 text-sm text-violet-700 underline" onClick={()=>setDeliveryVersion(v=>v+1)}>Refresh signed media/download links</button>}{artifacts ? <video crossOrigin="anonymous" controls className="aspect-video w-full rounded-xl bg-black" src={artifacts.video_url}>{artifacts.subtitles_url && <track kind="subtitles" src={artifacts.subtitles_url} srcLang="hi" label="हिंदी" default/>}</video> : <div className="flex aspect-video items-center justify-center rounded-xl bg-slate-950 p-8 text-center text-slate-300">सभी checks और notes generation पूरे होने पर verified video यहाँ मिलेगा।</div>}</section>
    <section className={panel}><h2 className="text-xl font-bold">05 · Complete notes & PDF</h2>{artifacts ? <><div className="my-4 flex gap-5"><button className="text-violet-700 underline" onClick={()=>{const url=URL.createObjectURL(new Blob([artifacts.notes || ''],{type:'text/plain;charset=utf-8'}));const link=document.createElement('a');link.href=url;link.download='topic-notes.txt';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}}>Notes download</button>{artifacts.pdf_notes_url && <a className="text-violet-700 underline" href={artifacts.pdf_notes_url} target="_blank" rel="noreferrer">PDF download</a>}</div><pre className="max-h-96 overflow-auto whitespace-pre-wrap font-sans text-sm leading-7">{artifacts.notes}</pre></> : <p className="mt-3 text-slate-500">पूरा verified teaching content, definitions, formulas, visual explanations और source attribution.</p>}</section>
    <section className={panel}><h2 className="text-xl font-bold">06 · तीन revision questions</h2>{artifacts?.questions.map((q,i)=><details key={i} className="mt-3 rounded-lg bg-slate-50 p-4"><summary>{i+1}. {q.question}</summary><p className="mt-3">{q.answer}</p><p>{q.explanation}</p></details>) || <p className="mt-3 text-slate-500">इस lesson के ठीक तीन verified revision questions generation के बाद मिलेंगे।</p>}</section>
    <section className={panel}><h2 className="text-xl font-bold">07 · Source citations</h2>{job?.citations?.length ? <ul className="mt-3 space-y-2">{job.citations.map(c=><li key={c.source_id}><a href={c.url} target="_blank" rel="noreferrer" className="text-violet-700 underline">{c.title}</a> <span className="text-xs text-slate-500">{c.source_id}</span></li>)}</ul> : <p className="mt-3 text-slate-500">Retrieved evidence और claim provenance verification के बाद उपलब्ध होंगे।</p>}</section>
    <footer className="text-center text-sm text-slate-500">Learning completeness और factual accuracy, video length से पहले।</footer>
  </div></main>;
}
