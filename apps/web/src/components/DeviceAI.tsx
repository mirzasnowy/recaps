'use client';
import React from 'react';
import Link from 'next/link';
import { useOptions } from './Access';
import {
  checkConnection,
  defaults,
  providers,
  type Task,
  type Profile,
  type Provider,
} from '@/lib/device-ai';
import { btnSecondary, inputCls } from './ui';
import './device-tools.css';

function useProfiles(account?: string | null) {
  const previousAccount = React.useRef(account);
  const [profiles, setProfiles] = React.useState(() => ({
    text: defaults('local', 'text'),
    audio: defaults('local', 'audio'),
  }));
  // Do not remount the active recorder when the initial account check completes.
  React.useEffect(() => {
    if (account === undefined) return;
    if (previousAccount.current !== undefined && previousAccount.current !== account)
      setProfiles((old) => ({ text: { ...old.text, key: '' }, audio: { ...old.audio, key: '' } }));
    previousAccount.current = account;
  }, [account]);
  React.useEffect(() => {
    for (const task of ['text', 'audio'] as const) {
      try {
        const saved = JSON.parse(localStorage.getItem('recaps-ai-' + task) || 'null');
        if (!saved || !Object.hasOwn(providers, saved.provider) || typeof saved.model !== 'string') continue;
        const profile = defaults(saved.provider, task);
        profile.model = saved.model;
        if (['custom', 'ollama'].includes(profile.provider) && typeof saved.base === 'string')
          profile.base = saved.base;
        setProfiles((old) => ({ ...old, [task]: profile }));
      } catch {
        /* Storage may be disabled. */
      }
    }
  }, []);
  function update(task: Task, value: Profile) {
    setProfiles((old) => ({ ...old, [task]: value }));
    const { provider, base, model } = value;
    try {
      const safeBase = /[?#@]/.test(base) ? '' : base;
      localStorage.setItem('recaps-ai-' + task, JSON.stringify({ provider, base: safeBase, model }));
    } catch {
      /* Keep using the in-memory profile. */
    }
  }
  return { profiles, update };
}

const ProfilesContext = React.createContext<ReturnType<typeof useProfiles> | null>(null);

export function DeviceAIProvider({
  children,
  account,
}: {
  children: React.ReactNode;
  account?: string | null;
}) {
  return <ProfilesContext.Provider value={useProfiles(account)}>{children}</ProfilesContext.Provider>;
}

export function useDeviceAI() {
  const ai = React.useContext(ProfilesContext);
  if (!ai) throw new Error('Missing device AI provider');
  return ai;
}

function ProfileEditor({
  task,
  profile: p,
  update,
  signedIn,
}: {
  task: Task;
  profile: Profile;
  update: (task: Task, p: Profile) => void;
  signedIn: boolean;
}) {
  const [message, setMessage] = React.useState('');
  const [testing, setTesting] = React.useState(false);
  const options = useOptions();
  const title = task === 'audio' ? 'Transkripsi rekaman' : 'Ringkasan dan tanya jawab';
  const services = (Object.keys(providers) as Provider[]).filter(
    (id) => !['local', 'recaps'].includes(id) && (task === 'text' || id === 'custom' || providers[id][3]),
  );
  const custom = p.provider === 'custom' || p.provider === 'ollama';
  function edit(changes: Partial<Profile>) {
    setMessage('');
    update(task, { ...p, ...changes });
  }
  return (
    <fieldset id={task === 'text' ? 'llm' : 'audio'} className="provider-editor" disabled={testing}>
      <legend className="sr-only">{title}</legend>
      <div className="provider-intro">
        <h3>{title}</h3>
        <p className="hint">
          {task === 'audio'
            ? 'Pilih Whisper dari OpenAI, Groq, atau server sendiri.'
            : 'Pilih model bahasa (LLM) seperti GPT, Gemini, atau Claude.'}
        </p>
      </div>
      <div className="stack provider-fields">
        <select
          aria-label={title}
          className={inputCls}
          value={p.provider}
          onChange={(e) => edit(defaults(e.target.value as Provider, task))}
        >
          <option value="local">{task === 'audio' ? 'Tulis atau tempel teks' : 'Di perangkat'}</option>
          {task === 'text' && <option value="recaps">AI Recaps · kuota akun</option>}
          <optgroup label={task === 'audio' ? 'Kunci API sendiri (BYOK)' : 'Model bahasa sendiri (BYOK)'}>
            {services.map((id) => (
              <option key={id} value={id}>
                {providers[id][0]}
              </option>
            ))}
          </optgroup>
        </select>
        {p.provider === 'local' ? (
          <p className="hint">
            {task === 'audio'
              ? 'Ketik sendiri atau pilih layanan transkripsi otomatis.'
              : 'Kutipan dicari langsung di browser, tanpa mengirim teks.'}
          </p>
        ) : p.provider === 'recaps' ? (
          <p className="hint">
            {signedIn ? (
              options.data?.extractive ? (
                'AI Recaps belum tersedia. Pilih Di perangkat atau gunakan kunci penyedia lain.'
              ) : (
                'Memakai kuota akunmu setelah kamu setuju mengirim teks.'
              )
            ) : (
              <Link href="/login?next=%2Fapp%2Fsettings%3Ftab%3Dai" className="text-action">
                Masuk untuk memakai AI Recaps
              </Link>
            )}
          </p>
        ) : (
          <>
            {custom && (
              <label>
                Alamat dasar API
                <input
                  type="url"
                  className={inputCls}
                  value={p.base}
                  placeholder="https://ai.example.com/v1"
                  autoComplete="off"
                  onChange={(e) => edit({ base: e.target.value, key: '' })}
                />
              </label>
            )}
            <label>
              Model
              <input
                className={inputCls}
                value={p.model}
                onChange={(e) => edit({ model: e.target.value })}
                autoComplete="off"
              />
            </label>
            <label>
              Kunci API {custom ? '(jika perlu)' : ''}
              <input
                type="password"
                className={inputCls}
                autoComplete="off"
                spellCheck={false}
                value={p.key}
                onChange={(e) => edit({ key: e.target.value })}
              />
            </label>
            <p className="hint">
              Kunci aktif selama ruang kerja terbuka di tab ini dan terhapus saat halaman dimuat ulang. Biaya
              mengikuti tarif penyedia.
            </p>
            <div className="row">
              <button
                type="button"
                className={btnSecondary}
                onClick={async () => {
                  setTesting(true);
                  try {
                    setMessage(await checkConnection(p));
                  } catch (e) {
                    setMessage((e as Error).message);
                  } finally {
                    setTesting(false);
                  }
                }}
              >
                {testing ? 'Memeriksa…' : 'Tes koneksi'}
              </button>
              {p.key && (
                <button className="text-action" type="button" onClick={() => edit({ key: '' })}>
                  Hapus kunci
                </button>
              )}
            </div>
            <p className="hint" role="status">
              {message || 'Tes koneksi tidak mengirim data rapat.'}
            </p>
          </>
        )}
      </div>
    </fieldset>
  );
}
export function DeviceAI({ ai, signedIn }: { ai: ReturnType<typeof useDeviceAI>; signedIn: boolean }) {
  return (
    <section id="ai" className="panel device-tools stack">
      <header>
        <h2>Atur AI</h2>
        <p className="hint">
          Di Mode Privat, kamu bisa pakai kunci API sendiri (BYOK). Pilih layanan untuk suara dan teks secara
          terpisah.
        </p>
      </header>
      <div className="provider-grid">
        {(['audio', 'text'] as const).map((task) => (
          <ProfileEditor
            key={task}
            task={task}
            profile={ai.profiles[task]}
            update={ai.update}
            signedIn={signedIn}
          />
        ))}
      </div>
      {signedIn && (
        <p className="hint provider-cloud">
          Ingin memakai kuota transkripsi Recaps?{' '}
          <Link href="/app/new" className="underline">
            Unggah rekaman ke cloud
          </Link>
        </p>
      )}
    </section>
  );
}
