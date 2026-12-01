'use client';

import { useEffect, useState } from 'react';

const levels = ['कक्षा 6–8', 'कक्षा 9–10', 'कक्षा 11–12', 'B.Tech / Graduation'];
const subjects: Record<string, string[]> = {
  'कक्षा 6–8': ['विज्ञान', 'गणित', 'सामाजिक विज्ञान', 'अंग्रेज़ी', 'कंप्यूटर'],
  'कक्षा 9–10': ['विज्ञान', 'गणित', 'सामाजिक विज्ञान', 'अंग्रेज़ी', 'कंप्यूटर'],
  'कक्षा 11–12': ['Physics', 'Chemistry', 'Mathematics', 'Biology', 'Computer Science'],
  'B.Tech / Graduation': ['Data Structures', 'Artificial Intelligence', 'Machine Learning', 'Mathematics', 'Programming', 'Computer Networks'],
};
const stages = ['विषय पर research', 'Script तैयार करना', 'तथ्यों की जाँच', 'Voice-over और visuals', 'वीडियो तैयार करना'];
const questions = ['इस topic का सबसे महत्वपूर्ण concept क्या है?', 'सीखी हुई जानकारी को एक उदाहरण से कैसे समझाएँगे?', 'इस topic से जुड़ा एक मुख्य technical term बताइए।'];

function Field({ id, label, value, options, onChange }: { id: string; label: string; value: string; options: string[]; onChange: (value: string) => void }) {
  return <div><label htmlFor={id} className="mb-2 block text-sm font-semibold text-slate-700">{label}</label><select id={id} value={value} onChange={e => onChange(e.target.value)} className="w-full rounded-xl border border-slate-200 bg-white px-3.5 py-3 text-sm outline-none focus:border-violet-500 focus:ring-4 focus:ring-violet-100">{options.map(o => <option key={o}>{o}</option>)}</select></div>;
}

export default function Home() {
  const [topic, setTopic] = useState('');
  const [level, setLevel] = useState(levels[2]);
  const [subject, setSubject] = useState(subjects[levels[2]][0]);
  const [language, setLanguage] = useState('Hindi + Hinglish');
  const [length, setLength] = useState('3–5 मिनट');
  const [progress, setProgress] = useState(0);
  const [running, setRunning] = useState(false);
  const [started, setStarted] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => setProgress(value => {
      const next = Math.min(value + 5, 100);
      if (next === 100) setRunning(false);
      return next;
    }), 350);
    return () => window.clearInterval(timer);
  }, [running]);

  function generate() {
    if (topic.trim().length < 2) { setError('कृपया कम-से-कम 2 अक्षरों का topic लिखें।'); return; }
    setError('');
    setProgress(0);
    setStarted(true);
    setRunning(true);
  }

  const stageIndex = Math.min(Math.floor(progress / 20), stages.length - 1);

  return <main className="min-h-screen bg-[#f7f7fb] text-slate-900">
    <header className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-7xl items-center justify-between px-5 py-4 sm:px-8">
        <div className="flex items-center gap-3"><span className="flex h-10 w-10 items-center justify-center rounded-2xl bg-violet-700 text-xl font-black text-white">शि</span><div><p className="font-extrabold">Hindi AI Teacher</p><p className="text-[11px] text-slate-500">सीखें, समझें, आगे बढ़ें</p></div></div>
        <span className="rounded-full bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-700">● आपका AI शिक्षक तैयार है</span>
      </div>
    </header>

    <div className="mx-auto max-w-7xl px-5 py-8 sm:px-8 sm:py-12">
      <section className="mb-9 max-w-3xl">
        <p className="inline-flex rounded-full border border-violet-100 bg-white px-3 py-1.5 text-xs font-semibold text-violet-700">✦ पढ़ाई अब आपकी भाषा में</p>
        <h1 className="mt-5 text-3xl font-black leading-tight tracking-tight sm:text-5xl">मुश्किल topic को <span className="text-violet-700">आसान</span> बनाइए।</h1>
        <p className="mt-4 max-w-2xl text-sm leading-7 text-slate-600 sm:text-base">अपना topic और class चुनें। आपको मिलेगा एक सरल explainer, teacher-style voice-over, notes और revision questions।</p>
      </section>

      <div className="grid items-start gap-7 lg:grid-cols-[minmax(0,1.05fr)_minmax(340px,0.95fr)]">
        <section className="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm sm:p-7">
          <p className="text-xs font-bold tracking-[0.16em] text-violet-700">01 · अपनी पढ़ाई सेट करें</p><h2 className="mt-1 text-xl font-bold">आप क्या सीखना चाहते हैं?</h2><p className="mt-1 mb-5 text-sm text-slate-500">एक बार में एक ही topic का explainer बनाएँ।</p>
          <div className="space-y-5">
            <div><label htmlFor="topic" className="mb-2 block text-sm font-semibold text-slate-700">Topic का नाम</label><input id="topic" value={topic} onChange={e => setTopic(e.target.value)} maxLength={240} placeholder="जैसे: Photosynthesis, Binary Search..." className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3.5 text-sm outline-none placeholder:text-slate-400 focus:border-violet-500 focus:bg-white focus:ring-4 focus:ring-violet-100" /><div className="mt-1.5 flex justify-between text-xs"><span className={error ? 'text-rose-600' : 'text-slate-400'}>{error || 'जिस topic को समझना है, उसका नाम लिखें।'}</span><span className="text-slate-400">{topic.length}/240</span></div></div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field id="level" label="आपकी Class / Level" value={level} options={levels} onChange={v => { setLevel(v); setSubject(subjects[v][0]); }} />
              <Field id="subject" label="Subject चुनें" value={subject} options={subjects[level]} onChange={setSubject} />
              <Field id="language" label="समझाने की भाषा" value={language} options={['Hindi + Hinglish', 'सरल हिंदी', 'Hinglish']} onChange={setLanguage} />
              <Field id="length" label="वीडियो की लंबाई" value={length} options={['3–5 मिनट', '5–7 मिनट', '8–10 मिनट']} onChange={setLength} />
            </div>
            <div className="rounded-2xl bg-violet-50 p-4"><p className="text-sm font-semibold text-violet-950">आपके explainer में मिलेगा</p><div className="mt-3 grid grid-cols-2 gap-2 text-xs text-violet-900 sm:grid-cols-3">{['हिंदी subtitles','आसान diagrams','Teacher voice-over','Short notes','3 revision सवाल','Source citations'].map(x => <span key={x}>✓ {x}</span>)}</div></div>
            <button onClick={generate} disabled={running} className="flex w-full items-center justify-center gap-2 rounded-xl bg-violet-700 px-5 py-4 text-sm font-bold text-white shadow-lg shadow-violet-200 transition hover:bg-violet-800 focus:outline-none focus:ring-4 focus:ring-violet-200 disabled:cursor-wait disabled:opacity-70"><span>▶</span>{running ? 'डेमो चल रहा है…' : 'वीडियो बनाओ'}<span className="ml-auto text-violet-200">→</span></button>
            <p className="text-center text-[11px] leading-5 text-slate-400">यह UI preview है। वास्तविक video generation के लिए backend API integration अगला चरण है।</p>
          </div>
        </section>

        <section className="space-y-5">
          <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
            <p className="text-xs font-bold tracking-[0.16em] text-violet-700">02 · GENERATION STATUS</p><h2 className="mt-1 text-xl font-bold">आपका वीडियो तैयार हो रहा है</h2><p className="mt-1 mb-5 text-sm text-slate-500">Research से final video तक हर चरण यहाँ देख पाएँगे।</p>
            {!started ? <div className="flex min-h-40 flex-col items-center justify-center rounded-2xl border border-dashed border-slate-200 bg-slate-50 px-5 text-center"><span className="text-3xl">🎬</span><p className="mt-3 text-sm font-semibold text-slate-700">अभी कोई वीडियो शुरू नहीं हुआ</p><p className="mt-1 text-xs text-slate-500">Topic भरकर “वीडियो बनाओ” दबाएँ।</p></div> : <div className="rounded-2xl bg-slate-50 p-4"><div className="flex justify-between"><span className="text-sm font-semibold text-slate-800">{progress === 100 ? 'डेमो पूरा हुआ' : stages[stageIndex]}</span><span className="text-sm font-bold tabular-nums text-violet-700">{progress}%</span></div><div className="mt-3 h-2.5 overflow-hidden rounded-full bg-slate-200"><div className="h-full rounded-full bg-violet-600 transition-all duration-300" style={{ width: progress + '%' }} /></div><div className="mt-4 space-y-2">{stages.map((stage,i) => <div key={stage} className="flex items-center gap-2 text-xs"><span className={progress >= (i+1)*20 ? 'text-emerald-600' : i === stageIndex && progress < 100 ? 'text-violet-700' : 'text-slate-300'}>{progress >= (i+1)*20 ? '✓' : '○'}</span><span className={progress >= (i+1)*20 ? 'text-slate-700' : 'text-slate-400'}>{stage}</span></div>)}</div>{progress === 100 && <p className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs leading-5 text-amber-800">यह केवल progress demo है। असली वीडियो अभी backend से generate नहीं हुआ है।</p>}</div>}
          </div>
          <div className="overflow-hidden rounded-3xl border border-slate-200 bg-slate-950 shadow-sm">
            <div className="flex items-center justify-between px-5 py-4"><div><p className="text-xs font-semibold text-violet-300">03 · VIDEO PLAYER</p><h3 className="mt-1 text-sm font-bold text-white">आपका Explainer Video</h3></div><span className="rounded-full bg-white/10 px-2.5 py-1 text-[10px] text-slate-300">MP4</span></div>
            <div className="flex aspect-video flex-col items-center justify-center bg-gradient-to-br from-violet-950 via-slate-900 to-slate-950 px-5 text-center"><div className="flex h-14 w-14 items-center justify-center rounded-full border border-white/20 bg-white/10 text-xl text-white">▶</div><p className="mt-4 text-sm font-semibold text-white">वीडियो यहाँ दिखाई देगा</p><p className="mt-1 max-w-xs text-xs leading-5 text-slate-400">Generation पूरी होने और video file मिलने के बाद player सक्रिय होगा।</p></div>
            <div className="flex items-center justify-between border-t border-white/10 px-5 py-3 text-[11px] text-slate-400"><span>हिंदी subtitles · Teacher voice</span><span>अवधि: {length}</span></div>
          </div>
        </section>
      </div>

      <section className="mt-8 grid gap-5 lg:grid-cols-2">
        <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6"><p className="text-xs font-bold tracking-[0.16em] text-violet-700">04 · QUICK NOTES</p><h2 className="mt-1 text-xl font-bold">आपके Short Notes</h2><p className="mt-1 mb-5 text-sm text-slate-500">वीडियो के मुख्य points यहाँ आसान भाषा में मिलेंगे।</p><div className="rounded-2xl border border-dashed border-slate-200 bg-slate-50 p-5"><p className="text-sm font-semibold text-slate-700">Notes अभी तैयार नहीं हैं</p><p className="mt-1 text-xs leading-5 text-slate-500">वीडियो generate होने के बाद यहाँ definitions, मुख्य बिंदु और जरूरी formulas दिखेंगे।</p></div></div>
        <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6"><p className="text-xs font-bold tracking-[0.16em] text-violet-700">05 · TEST YOURSELF</p><h2 className="mt-1 text-xl font-bold">3 Revision Questions</h2><p className="mt-1 mb-5 text-sm text-slate-500">सीखी हुई बातों को याद रखने के लिए छोटे सवाल।</p><div className="space-y-3">{questions.map((q,i) => <div key={q} className="flex gap-3 rounded-xl bg-slate-50 p-3.5"><span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-violet-100 text-xs font-bold text-violet-700">{i+1}</span><p className="pt-1 text-sm leading-5 text-slate-700">{q}</p></div>)}</div><p className="mt-3 text-[11px] text-slate-400">ये sample questions हैं; topic-based सवाल generation के बाद आएँगे।</p></div>
      </section>

      <section className="mt-5 rounded-3xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6"><p className="text-xs font-bold tracking-[0.16em] text-violet-700">06 · TRUSTED LEARNING</p><h2 className="mt-1 text-xl font-bold">Sources और References</h2><p className="mt-1 mb-5 text-sm text-slate-500">महत्वपूर्ण facts के साथ भरोसेमंद स्रोतों के links दिए जाएँगे।</p><div className="flex flex-col gap-3 rounded-2xl border border-dashed border-slate-200 bg-slate-50 p-5 sm:flex-row sm:items-center"><span className="text-2xl">🔎</span><div><p className="text-sm font-semibold text-slate-700">Sources अभी उपलब्ध नहीं हैं</p><p className="mt-1 text-xs leading-5 text-slate-500">Research और fact-checking पूरी होने के बाद हर verified claim के साथ source title, publisher और link दिखेगा।</p></div></div></section>
      <footer className="mt-10 border-t border-slate-200 py-6 text-center text-xs text-slate-400">Hindi AI Teacher · सही जानकारी, सरल भाषा, बेहतर सीखना।</footer>
    </div>
  </main>;
}
