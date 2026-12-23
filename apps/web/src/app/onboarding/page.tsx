'use client';

import React from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { currentUser, apiFetch } from '@/lib/api';
import { isUnauthorized, messageForError } from '@/lib/errors';

import { Entry } from '@/components/chrome';
import { Alert, btnPrimary, btnSecondary, ErrorState, Field, inputCls, Spinner } from '@/components/ui';

const HABITS = ['Rapat online', 'Kuliah online', 'Tatap muka'] as const;

export default function OnboardingPage() {
  const router = useRouter();
  const qc = useQueryClient();
  const me = useQuery({ queryKey: ['me'], queryFn: currentUser });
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
      const profileText = [`Kebiasaan: ${habit}.`, withProfile && profile.trim() ? profile.trim() : '']
        .filter(Boolean)
        .join('\n');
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
    <Entry pose={step === 1 ? 'listen' : step === 2 ? 'lock' : 'write'}>
      {me.isPending ? (
        <Spinner label="Memuat akun…" />
      ) : me.isError ? (
        <ErrorState error={me.error} onRetry={() => me.refetch()} />
      ) : (
        <>
          <h1 className="sr-only">Siapkan Recaps</h1>
          <p className="hint mb-3" aria-live="polite">
            Langkah {step} dari 3
          </p>
          <progress max="3" value={step} aria-label="Penyiapan akun" />
          {error && <Alert kind="error">{error}</Alert>}
          <div className="step stack mt-6" key={step}>
            {step === 1 ? (
              <fieldset className="stack">
                <legend className="mb-5">Apa yang sering kamu rekam?</legend>
                {HABITS.map((h) => (
                  <label className="choice" key={h}>
                    <input
                      name="habit"
                      type="radio"
                      checked={h === habit}
                      onChange={() => setHabit(h)}
                    />
                    {h}
                  </label>
                ))}
              </fieldset>
            ) : step === 2 ? (
              <fieldset className="stack">
                <legend className="mb-5">Pilih mode awal</legend>
                <label className="choice">
                  <input
                    type="radio"
                    name="mode"
                    checked={mode === 'cloud'}
                    onChange={() => setMode('cloud')}
                  />
                  <span>
                    Cloud
                    <small>
                      Transkripsi di server. AI dapat menerima kutipan yang relevan untuk menjawab
                      pertanyaan.
                    </small>
                  </span>
                </label>
                <label className="choice">
                  <input
                    type="radio"
                    name="mode"
                    checked={mode === 'private'}
                    onChange={() => setMode('private')}
                  />
                  <span>
                    Privat
                    <small>
                      Catatan disimpan di browser ini. Pengenalan suara browser dapat memakai layanan
                      eksternal.
                    </small>
                  </span>
                </label>
              </fieldset>
            ) : (
              <>
                <h2>Beri Recaps konteks</h2>
                <p className="muted">
                  Ceritakan peranmu atau gaya jawaban yang kamu inginkan. Kamu juga bisa menambahkan{' '}
                  <Link className="underline" href="/app/kb">
                    dokumen
                  </Link>{' '}
                  nanti.
                </p>
                <Field id="profile" label="Tentang kamu (opsional)">
                  <textarea
                    id="profile"
                    rows={4}
                    className={inputCls}
                    value={profile}
                    onChange={(e) => setProfile(e.target.value)}
                    placeholder="Saya memimpin tim produk. Sertakan tenggat dan penanggung jawabnya."
                  />
                </Field>
              </>
            )}
            <div className="row">
              {step > 1 && (
                <button className={btnSecondary} disabled={busy} onClick={() => setStep(step - 1)}>
                  Kembali
                </button>
              )}
              {step === 3 && (
                <button disabled={busy} className="text-action" onClick={() => finish(false)}>
                  Lewati
                </button>
              )}
              <button
                className={btnPrimary + ' flex-1'}
                disabled={busy}
                onClick={() => (step < 3 ? setStep(step + 1) : finish(true))}
              >
                {busy ? 'Menyimpan…' : step === 3 ? 'Selesai' : 'Lanjut'}
              </button>
            </div>
          </div>
        </>
      )}
    </Entry>
  );
}
