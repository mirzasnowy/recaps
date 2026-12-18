'use client';

import React from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch } from '@/lib/api';
import { isUnauthorized, messageForError } from '@/lib/errors';
import type { User } from '@/lib/types';
import { PublicFooter, PublicHeader } from '@/components/chrome';
import { Alert, btnPrimary, btnSecondary, cardCls, ErrorState, Field, inputCls, Spinner } from '@/components/ui';

const HABITS = ['Rapat online', 'Kuliah online', 'Tatap muka'] as const;

export default function OnboardingPage() {
  const router = useRouter();
  const qc = useQueryClient();
  const me = useQuery({ queryKey: ['me'], queryFn: () => apiFetch<User>('/me') });
  const [step, setStep] = React.useState(1);
  const [habit, setHabit] = React.useState<string>('Rapat online');
  const [mode, setMode] = React.useState<'cloud' | 'private'>('cloud');
  const [profile, setProfile] = React.useState('');
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    if (me.isError && isUnauthorized(me.error)) router.replace('/login?next=/onboarding');
  }, [me.isError, me.error, router]);

  async function finish(withProfile: boolean) {
    setBusy(true);
    setError(null);
    try {
      const profileText = [
        `Kebiasaan: ${habit}.`,
        withProfile && profile.trim() ? profile.trim() : '',
      ].filter(Boolean).join('\n');
      await apiFetch('/me', {
        method: 'PATCH',
        body: { default_mode: mode, profile_text: profileText },
      });
      await qc.invalidateQueries({ queryKey: ['me'] });
      router.replace(mode === 'private' ? '/app/private' : '/app');
    } catch (err) {
      setError(messageForError(err));
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <main className="mx-auto w-full max-w-2xl flex-1 px-4 py-12">
        {me.isPending ? <Spinner label="Memuat akunmu…" /> : null}
        {me.isError && !isUnauthorized(me.error) ? (
          <ErrorState error={me.error} onRetry={() => me.refetch()} />
        ) : null}
        {me.data ? (
          <div className={cardCls}>
            <p className="text-sm text-zinc-500">Langkah {step} dari 3</p>
            <div className="mt-2 flex gap-2" aria-hidden>
              {[1, 2, 3].map((n) => (
                <span key={n} className={`h-1.5 flex-1 rounded-full ${n <= step ? 'bg-teal-700' : 'bg-zinc-200 dark:bg-zinc-700'}`} />
              ))}
            </div>
            {error ? <div className="mt-4"><Alert kind="error">{error}</Alert></div> : null}

            {step === 1 ? (
              <fieldset className="mt-6">
                <legend className="text-xl font-semibold">Pilih kebiasaanmu</legend>
                <div className="mt-4 grid gap-3 sm:grid-cols-3">
                  {HABITS.map((h) => (
                    <label key={h}
                      className={`cursor-pointer rounded-xl border p-4 text-sm font-medium ${habit === h ? 'border-teal-700 bg-teal-50 dark:bg-teal-950/40' : 'border-zinc-200 dark:border-zinc-700'}`}>
                      <input type="radio" name="habit" value={h} checked={habit === h}
                        onChange={() => setHabit(h)} className="mr-2 accent-teal-700" />
                      {h}
                    </label>
                  ))}
                </div>
                <button type="button" className={`${btnPrimary} mt-6`} onClick={() => setStep(2)}>Lanjut</button>
              </fieldset>
            ) : null}

            {step === 2 ? (
              <fieldset className="mt-6">
                <legend className="text-xl font-semibold">Pilih mode awal</legend>
                <div className="mt-4 grid gap-3 sm:grid-cols-2">
                  <label className={`cursor-pointer rounded-xl border p-4 ${mode === 'cloud' ? 'border-teal-700 bg-teal-50 dark:bg-teal-950/40' : 'border-zinc-200 dark:border-zinc-700'}`}>
                    <input type="radio" name="mode" checked={mode === 'cloud'}
                      onChange={() => setMode('cloud')} className="mr-2 accent-teal-700" />
                    <span className="font-medium">Cloud</span>
                    <span className="mt-1 block text-sm text-zinc-600 dark:text-zinc-300">
                      Disarankan, hasil terbaik. Audio diproses di server; transkrip dikirim ke penyedia AI untuk jawaban.
                    </span>
                  </label>
                  <label className={`cursor-pointer rounded-xl border p-4 ${mode === 'private' ? 'border-teal-700 bg-teal-50 dark:bg-teal-950/40' : 'border-zinc-200 dark:border-zinc-700'}`}>
                    <input type="radio" name="mode" checked={mode === 'private'}
                      onChange={() => setMode('private')} className="mr-2 accent-teal-700" />
                    <span className="font-medium">Privat</span>
                    <span className="mt-1 block text-sm text-zinc-600 dark:text-zinc-300">
                      Data tetap di perangkatmu, hasil lebih terbatas. Tidak ada audio atau transkrip yang keluar dari perangkat.
                    </span>
                  </label>
                </div>
                <div className="mt-6 flex gap-3">
                  <button type="button" className={btnSecondary} onClick={() => setStep(1)}>Kembali</button>
                  <button type="button" className={btnPrimary} onClick={() => setStep(3)}>Lanjut</button>
                </div>
              </fieldset>
            ) : null}

            {step === 3 ? (
              <div className="mt-6">
                <h2 className="text-xl font-semibold">Tambah konteks (opsional)</h2>
                <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-300">
                  Upload dokumen atau tulis ringkasan tentang dirimu agar jawaban lebih relevan.
                  Dokumen bisa ditambah kapan saja di{' '}
                  <Link href="/app/kb" className="text-teal-800 underline underline-offset-2 dark:text-teal-200">Knowledge base</Link>.
                </p>
                <div className="mt-4">
                  <Field id="profile" label="Tentang kamu"
                    hint="Misalnya peran, proyek aktif, dan gaya jawaban yang kamu inginkan.">
                    <textarea id="profile" rows={4} className={inputCls} value={profile}
                      onChange={(e) => setProfile(e.target.value)}
                      placeholder="Saya product manager di proyek X. Jawab singkat dan langsung, sebutkan tenggat bila ada." />
                  </Field>
                </div>
                <div className="mt-6 flex flex-wrap gap-3">
                  <button type="button" className={btnSecondary} onClick={() => setStep(2)} disabled={busy}>Kembali</button>
                  <button type="button" className={btnSecondary} onClick={() => finish(false)} disabled={busy}>
                    Lewati dulu
                  </button>
                  <button type="button" className={btnPrimary} onClick={() => finish(true)} disabled={busy}>
                    {busy ? 'Menyimpan…' : 'Selesai, mulai pakai Recaps'}
                  </button>
                </div>
              </div>
            ) : null}
          </div>
        ) : null}
      </main>
      <PublicFooter />
    </div>
  );
}
