'use client';
import React from 'react';
import Link from 'next/link';
import { Sparkles } from 'lucide-react';
import { checkConnection, defaults, providers, type Task, type Profile, type Provider } from '@/lib/device-ai';
import { btnSecondary, inputCls } from './ui';
import './device-tools.css';

function useProfiles() {
  const [profiles,setProfiles]=React.useState(()=>({text:defaults('local','text'),audio:defaults('local','audio')}));
  React.useEffect(()=>{
    for(const task of ['text','audio'] as const) {
      try {
        const saved=JSON.parse(localStorage.getItem('recaps-ai-'+task)||'null');
        if(!saved || !Object.hasOwn(providers,saved.provider) || typeof saved.model!=='string') continue;
        const profile=defaults(saved.provider,task);
        profile.model=saved.model;
        if(['custom','ollama'].includes(profile.provider) && typeof saved.base==='string')profile.base=saved.base;
        setProfiles(old=>({...old,[task]:profile}));
      } catch { /* Storage may be disabled. */ }
    }
  },[]);
  function update(task:Task,value:Profile) {
    setProfiles(old=>({...old,[task]:value}));
    const {provider,base,model}=value;
    try {
      const safeBase=/[?#@]/.test(base)?'':base;
      localStorage.setItem('recaps-ai-'+task,JSON.stringify({provider,base:safeBase,model}));
    } catch { /* Keep using the in-memory profile. */ }
  }
  return {profiles,update};
}

const ProfilesContext = React.createContext<ReturnType<typeof useProfiles> | null>(null);

export function DeviceAIProvider({children}:{children:React.ReactNode}) {
  return <ProfilesContext.Provider value={useProfiles()}>{children}</ProfilesContext.Provider>;
}

export function useDeviceAI() {
  const ai=React.useContext(ProfilesContext);
  if(!ai) throw new Error('Missing device AI provider');
  return ai;
}

function ProfileEditor({task,profile:p,update,signedIn}:{task:Task;profile:Profile;update:(task:Task,p:Profile)=>void;signedIn:boolean}) {
  const [message,setMessage]=React.useState('');
  const [testing,setTesting]=React.useState(false);
  const title=task==='audio'?'Transkripsi rekaman':'Ringkasan dan tanya jawab';
  const custom=p.provider==='custom'||p.provider==='ollama';
  function edit(changes:Partial<Profile>){setMessage('');update(task,{...p,...changes});}
  return <fieldset className="provider-editor" disabled={testing}>
    <legend>{title}</legend>
    <select aria-label={title} className={inputCls} value={p.provider}
      onChange={e=>edit(defaults(e.target.value as Provider,task))}>
      {(Object.keys(providers) as Provider[]).filter(id=>task==='text'||['local','custom'].includes(id)||providers[id][3]).map(id=>
        <option value={id} key={id}>{id==='local'&&task==='audio'?'Tulis atau tempel teks':providers[id][0]}</option>)}
    </select>
    {p.provider==='local'?<p className="hint">{task==='audio'?'Buka audio dan tambahkan transkrip sendiri. Untuk transkripsi otomatis, pilih penyedia.':'Recaps memilih kalimat penting dan mencari kutipan di browser ini.'}</p>:
      p.provider==='recaps'?<p className="hint">{signedIn?'Memakai kuota AI akunmu. Hanya teks yang kamu setujui yang dikirim.':<Link href="/login?next=%2Fapp%2Fsettings%3Ftab%3Dai" className="text-action">Masuk untuk memakai AI Recaps</Link>}</p>:
      <>
        {custom&&<label>Alamat dasar API<input type="url" className={inputCls} value={p.base} placeholder="https://ai.example.com/v1" autoComplete="off" onChange={e=>edit({base:e.target.value,key:''})}/></label>}
        <label>Model<input className={inputCls} value={p.model} onChange={e=>edit({model:e.target.value})} autoComplete="off"/></label>
        <label>Kunci API {custom?'(jika perlu)':''}<input type="password" className={inputCls} autoComplete="off" spellCheck={false} value={p.key} onChange={e=>edit({key:e.target.value})}/></label>
        <p className="hint">Kunci aktif selama ruang kerja terbuka di tab ini dan terhapus saat halaman dimuat ulang. Biaya mengikuti tarif penyedia.</p>
        <div className="row"><button type="button" className={btnSecondary} onClick={async()=>{
          setTesting(true); try { setMessage(await checkConnection(p)); }catch(e){setMessage((e as Error).message);} finally{setTesting(false);}
        }}>{testing?'Memeriksa…':'Tes koneksi'}</button>
        {p.key&&<button className="text-action" type="button" onClick={()=>edit({key:''})}>Hapus kunci</button>}</div>
        <p className="hint" role="status">{message||'Tes koneksi tidak mengirim data rapat.'}</p>
      </>}
  </fieldset>;
}
export function DeviceAI({ai,signedIn}:{ai:ReturnType<typeof useDeviceAI>;signedIn:boolean}) {
  return <section id="ai" className="panel device-tools stack">
    <h2 className="row"><Sparkles aria-hidden="true" size={18}/>Atur AI</h2>
    <p className="hint">Pilih cara mengolah rekaman dan teks. Kamu bisa menggunakan kunci sendiri tanpa langganan Recaps.</p>
    <div className="provider-grid">{(['audio','text'] as const).map(task=><ProfileEditor key={task} task={task} profile={ai.profiles[task]} update={ai.update} signedIn={signedIn}/>)}</div>
    {signedIn&&<Link href="/app/new" className="text-action">Transkripsi lewat cloud Recaps →</Link>}
  </section>;
}
