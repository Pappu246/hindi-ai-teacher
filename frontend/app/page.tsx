const levels = ['Class 6–8', 'Class 9–10', 'Class 11–12', 'B.Tech / Graduation'];
export default function Home() {
  return <main className='mx-auto flex min-h-screen max-w-5xl flex-col px-5 py-12 sm:px-8'>
    <header className='flex items-center justify-between'><strong className='text-lg'>📚 Hindi AI Teacher</strong><span className='rounded-full bg-violet-50 px-3 py-1 text-xs font-semibold text-violet-700'>MVP Preview</span></header>
    <section className='mx-auto mt-20 w-full max-w-3xl text-center'>
      <p className='text-sm font-semibold text-violet-700'>सीखना अब होगा आसान</p>
      <h1 className='mt-4 text-4xl font-bold tracking-tight sm:text-6xl'>अपना topic चुनें।<span className='block text-violet-700'>समझें अपनी भाषा में।</span></h1>
      <p className='mx-auto mt-6 max-w-2xl leading-7 text-slate-600'>किसी भी एक topic पर 3–5 मिनट का Hindi/Hinglish explainer — trusted sources, simple visuals और teacher-style voice-over के साथ।</p>
      <div className='mt-10 rounded-2xl border border-slate-200 bg-white p-6 text-left shadow-sm'>
        <label htmlFor='topic' className='text-sm font-semibold'>आप क्या सीखना चाहते हैं?</label><input id='topic' disabled placeholder='उदाहरण: Photosynthesis, Binary Search, Newton’s Laws' className='mt-2 w-full rounded-xl border border-slate-300 bg-slate-50 px-4 py-3 text-sm' />
        <label htmlFor='level' className='mt-5 block text-sm font-semibold'>अपनी class / level चुनें</label><select id='level' disabled className='mt-2 w-full rounded-xl border border-slate-300 bg-slate-50 px-4 py-3 text-sm'>{levels.map(level => <option key={level}>{level}</option>)}</select>
        <button disabled className='mt-6 w-full rounded-xl bg-violet-700 px-5 py-3 font-semibold text-white opacity-60'>Explainer बनाएं — जल्द आ रहा है</button><p className='mt-3 text-xs text-slate-500'>Generation pipeline अभी development में है।</p>
      </div>
    </section>
    <section className='mx-auto mt-16 grid w-full max-w-3xl gap-4 sm:grid-cols-3'>{[['01','Verified content','Important claims के साथ source citations'],['02','Hindi explanation','आपके class level के हिसाब से'],['03','Quick revision','Notes और 3 short questions']].map(([n,t,d]) => <article key={n} className='rounded-xl border border-slate-200 bg-white p-4'><p className='text-xs font-bold text-violet-700'>{n}</p><h2 className='mt-2 font-semibold'>{t}</h2><p className='mt-1 text-sm leading-6 text-slate-600'>{d}</p></article>)}</section>
    <footer className='mt-auto pt-16 text-center text-xs text-slate-500'>Hindi AI Teacher · Learn with clarity, verify with evidence.</footer>
  </main>;
}
