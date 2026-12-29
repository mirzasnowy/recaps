'use client';
import React from 'react';
import Link from 'next/link';
import { WhisperDownload } from './WhisperDownload';
import { AudioLines, MessagesSquare } from 'lucide-react';
import { useOptions } from './Access';
import {
  checkConnection,
  listDeviceModels,
  defaults,
  providers,
  type Task,
  type Profile,
  type Provider,
} from '@/lib/device-ai';
import { btnSecondary, inputCls } from './ui';
import './device-tools.css';
import AccountAI from './AccountAI';
import { useAiSettings, useBrowserAi } from '@/lib/account-ai';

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
        if (
          !saved ||
          (task === 'audio' && !['local', 'whisper'].includes(saved.provider)) ||
          (saved.provider === 'whisper' && task !== 'audio') ||
          !Object.hasOwn(providers, saved.provider) ||
          typeof saved.model !== 'string'
        )
          continue;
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
  return { profiles, update, account };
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
  const [models, setModels] = React.useState<string[]>([]);
  const options = useOptions();
  const title = task === 'audio' ? 'Transkripsi rekaman' : 'Ringkasan dan tanya jawab';
  const services = (Object.keys(providers) as Provider[]).filter(
    (id) =>
      !['local', 'recaps', 'whisper'].includes(id) &&
      (task === 'text' || id === 'custom' || providers[id][3]),
  );
  const custom = p.provider === 'custom' || p.provider === 'ollama';
  function edit(changes: Partial<Profile>) {
    setMessage('');
    if ('provider' in changes || 'base' in changes || 'key' in changes) setModels([]);
    update(task, { ...p, ...changes });
  }
  async function loadModels() {
    setTesting(true);
    setMessage('');
    try {
      const available = await listDeviceModels(p);
      setModels(available);
      const suggestion = defaults(p.provider, 'text').model;
      const selected = available.includes(p.model) ? p.model :
        available.includes(suggestion) ? suggestion : '';
      update(task, { ...p, model: selected });
      if (!available.length) setMessage('Penyedia belum mengembalikan model teks.');
    } catch (error) {
      setMessage((error as Error).message);
    } finally {
      setTesting(false);
    }
  }
  return (
    <fieldset id={task === 'text' ? 'llm' : 'audio'} className="provider-editor" disabled={testing}>
      <legend className="sr-only">{title}</legend>
      <h3 className="sr-only">{title}</h3>
      <div className="stack provider-fields">
        <label className="provider-select">
          {task === 'audio' ? 'Cara membuat transkrip' : 'Penyedia model bahasa'}
          <select
            aria-label={title}
            className={inputCls}
            value={p.provider}
            onChange={(e) => edit(defaults(e.target.value as Provider, task))}
          >
            <option value="local">{task === 'audio' ? 'Tulis atau tempel teks' : 'Di perangkat'}</option>
            {task === 'audio' && <option value="whisper">Whisper di perangkat · tanpa API</option>}
            {task === 'text' && <option value="recaps">AI Recaps · kuota akun</option>}
            {task === 'text' && <optgroup label="Model bahasa sendiri (BYOK)">
              {services.map((id) => (
                <option key={id} value={id}>
                  {providers[id][0]}
                </option>
              ))}
            </optgroup>}
          </select>
        </label>
        {p.provider === 'whisper' ? (
          <>
            <WhisperDownload />
            <details>
              <summary>Whisper Base</summary>
              <WhisperDownload size="base" />
            </details>
          </>
        ) : p.provider === 'local' ? (
          <p className="hint">
            {task === 'audio'
              ? 'Ketik sendiri atau gunakan Whisper di perangkat.'
              : 'Pencarian kutipan berjalan di browser. Pilih GPT, Gemini, Claude, atau model lain untuk memakai LLM.'}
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
              Kunci API {p.provider === 'custom' ? 'server lain' : providers[p.provider][0]}
              <input
                type="password"
                className={inputCls}
                autoComplete="off"
                spellCheck={false}
                value={p.key}
                onChange={(e) => edit({ key: e.target.value })}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    e.preventDefault();
                    void loadModels();
                  }
                }}
              />
            </label>
            <label>
              Model
              <select className={inputCls} value={p.model} onChange={(e) => edit({ model: e.target.value })}>
                <option value="">Muat daftar model dari penyedia</option>
                {(models.length ? models : p.model ? [p.model] : []).map((id) => (
                  <option key={id} value={id}>{id}</option>
                ))}
              </select>
            </label>
            <p className="hint">
              Kunci aktif selama ruang kerja terbuka di tab ini dan terhapus saat halaman dimuat ulang. Biaya
              mengikuti tarif penyedia.
            </p>
            <div className="row">
              <button type="button" className={btnSecondary} onClick={() => void loadModels()}>
                Muat daftar model
              </button>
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
  const [active, setActive] = React.useState<Task>('audio');
  const accountSettings = useAiSettings(ai.account);
  const browserAI = useBrowserAi(ai.account);
  const selected = accountSettings.data?.connection || browserAI.data;
  const label = accountSettings.data?.providers?.find((item) => item.id === selected?.provider)?.label ||
    (selected ? providers[selected.provider as Provider]?.[0] : undefined);
  React.useEffect(() => {
    function sync() {
      setActive(location.hash === '#llm' ? 'text' : 'audio');
    }
    sync();
    window.addEventListener('hashchange', sync);
    return () => window.removeEventListener('hashchange', sync);
  }, []);
  return (
    <section id="ai" className="panel device-tools stack">
      <header>
        <h2>Atur AI</h2>
        <p className="hint">Atur transkripsi di perangkat dan koneksi model bahasa untuk membuat ringkasan dan jawaban.</p>
      </header>
      <div className="provider-choice" role="group" aria-label="Jenis pemrosesan">
        {(['audio', 'text'] as const).map((task) => (
          <button type="button" key={task} aria-pressed={active === task} onClick={() => setActive(task)}>
            {task === 'audio' ? <AudioLines /> : <MessagesSquare />}
            <span>
              {task === 'audio' ? 'Transkripsi rekaman' : 'Ringkasan & tanya jawab'}
              <small>
                {ai.profiles[task].provider === 'local' && task === 'audio'
                  ? 'Teks manual'
                  : task === 'text' && ai.account
                    ? label || 'Belum terhubung'
                    : providers[ai.profiles[task].provider][0]}
              </small>
            </span>
          </button>
        ))}
      </div>
      {active === "text" && ai.account ? <div id="llm"><AccountAI key={ai.account} userId={ai.account} /></div> : <ProfileEditor
        key={active}
        task={active}
        profile={ai.profiles[active]}
        update={ai.update}
        signedIn={signedIn}
      />}
      {signedIn && active === 'audio' && (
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
