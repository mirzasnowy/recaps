'use client';

import React from 'react';
import Link from 'next/link';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, Trash2, Upload } from 'lucide-react';
import type { User } from '@/lib/types';
import { privateStore, type PrivateSession } from '@/lib/private';
import { apiFetch, apiFetchBlob } from '@/lib/api';
import { messageForError } from '@/lib/errors';
import { formatBytes, formatDate } from '@/lib/format';
import { btnPrimary, ConfirmDialog, ErrorState } from './ui';

type Note = {
  id: string;
  revision: number;
  title: string;
  updated_at: string;
  audio_bytes: number;
  text_bytes: number;
};
type Library = { items: Note[]; owner: string; limits: { count: number; text: number; audio: number } };
type Transfer = { session: PrivateSession; withAudio: boolean; copyId: string; revision: number };
type Action = { kind: 'send'; entries: Transfer[] } | { kind: 'restore' | 'remove'; note: Note };

function noteData(entry: Transfer, owner: string) {
  const { title, created_at, segments, summary = '' } = entry.session;
  return JSON.stringify({ title, created_at, segments, summary, owner, revision: entry.revision });
}

export function DeviceSync({ user, loading, returnTo }: { user?: User; loading: boolean; returnTo: string }) {
  const qc = useQueryClient();
  const [selected, setSelected] = React.useState<string[]>([]);
  const [audio, setAudio] = React.useState<string[]>([]);
  const [action, setAction] = React.useState<Action | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [notice, setNotice] = React.useState('');
  const [errors, setErrors] = React.useState<string[]>([]);
  const [restored, setRestored] = React.useState('');
  const local = useQuery({
    queryKey: ['device-library'],
    queryFn: privateStore.list,
    enabled: !!user,
    networkMode: 'always',
    staleTime: 0,
    gcTime: 0,
  });
  const library = useQuery({
    queryKey: ['device-notes', user?.id],
    queryFn: () => apiFetch<Library>('/device/notes'),
    enabled: !!user,
    retry: false,
    networkMode: 'always',
    gcTime: 0,
  });
  const data = library.data?.owner === user?.id ? library.data : undefined;
  const sessions = local.data ?? [];

  function review() {
    if (!user || !data) return;
    const entries = sessions
      .filter((s) => selected.includes(s.id))
      .map((session) => {
        const link = session.sync?.owner === user.id ? session.sync : undefined;
        const remote = data.items.find((note) => note.id === link?.id);
        return {
          session,
          withAudio: audio.includes(session.id),
          copyId: link?.id ?? session.id,
          revision: remote ? link!.revision : 0,
        };
      });
    if (entries.length) setAction({ kind: 'send', entries });
  }

  async function perform() {
    if (!action || !user || !data || busy) return;
    setBusy(true);
    setNotice('');
    setErrors([]);
    setRestored('');
    try {
      if (action.kind === 'send') {
        const sent: string[] = [];
        const failed: string[] = [];
        for (const entry of action.entries) {
          const { session, withAudio, copyId } = entry;
          try {
            const form = new FormData();
            const payload = noteData(entry, user.id);
            if (new Blob([payload]).size > 1_000_000) throw new Error('Teks melebihi 1 MB.');
            form.append('data', payload);
            if (withAudio && session.audio) form.append('audio', session.audio, 'rekaman');
            const result = await apiFetch<Note>('/device/notes/' + copyId, { method: 'PUT', body: form });
            await privateStore.setSync(session.id, { owner: user.id, id: copyId, revision: result.revision });
            sent.push(session.id);
          } catch (err) {
            failed.push(session.title + ' — ' + messageForError(err));
          }
        }
        setSelected((ids) => ids.filter((id) => !sent.includes(id)));
        setAudio((ids) => ids.filter((id) => !sent.includes(id)));
        setErrors(failed);
        setNotice(sent.length + ' dari ' + action.entries.length + ' catatan tersalin ke cloud.');
      } else if (action.kind === 'restore') {
        const note = await apiFetch<PrivateSession & Note & { owner: string }>(
          '/device/notes/' + action.note.id,
        );
        if (note.owner !== user.id || note.revision !== action.note.revision)
          throw new Error('Salinan berubah. Periksa versi terbaru dan coba lagi.');
        const blob = note.audio_bytes
          ? await apiFetchBlob('/device/notes/' + note.id + '/audio?revision=' + note.revision)
          : null;
        const id = crypto.randomUUID();
        await privateStore.save({
          id,
          title: note.title,
          created_at: note.created_at,
          segments: note.segments,
          summary: note.summary,
          audio: blob,
          audio_type: blob?.type,
          sync: { owner: user.id, id: note.id, revision: note.revision },
        });
        setNotice('Salinan tersimpan di perangkat ini.');
        setRestored(id);
      } else {
        await apiFetch('/device/notes/' + action.note.id + '?revision=' + action.note.revision, {
          method: 'DELETE',
        });
        setNotice('Salinan di cloud sudah dihapus. Catatan di perangkat tetap ada.');
      }
    } catch (err) {
      setErrors([messageForError(err)]);
    } finally {
      await Promise.all([library.refetch(), qc.invalidateQueries({ queryKey: ['device-library'] })]);
      setAction(null);
      setBusy(false);
    }
  }

  if (loading) return <p role="status">Memeriksa akun…</p>;
  if (!user)
    return (
      <section className="panel stack">
        <h2>Salinan di cloud</h2>
        <p className="hint">
          Masuk untuk menyalin catatan pilihanmu ke perangkat lain. Catatan lokal tetap bisa dibuka tanpa
          akun.
        </p>
        <Link className={btnPrimary + ' self-start'} href={'/login?next=' + encodeURIComponent(returnTo)}>
          Masuk ke Recaps
        </Link>
      </section>
    );
  if (library.isError) return <ErrorState error={library.error} onRetry={() => library.refetch()} />;
  if (local.isError) return <ErrorState error={local.error} onRetry={() => local.refetch()} />;
  if (!data || local.isPending) return <p role="status">Memuat catatan…</p>;
  const audioCount = action?.kind === 'send' ? action.entries.filter((e) => e.withAudio).length : 0;

  return (
    <div className="stack device-tools">
      <section className="panel stack">
        <h2>Transfer ke cloud</h2>
        <p className="hint">
          Pilih catatan yang ingin disalin ke {user.email}. Judul, transkrip, dan ringkasan akan ikut
          tersalin. Catatan asli tetap di perangkat ini.
        </p>
        {sessions.length ? (
          <fieldset className="transfer-list" disabled={busy}>
            <legend className="sr-only">Catatan di perangkat ini</legend>
            {sessions.map((session) => {
              const checked = selected.includes(session.id);
              const size = session.audio?.size ?? 0;
              const audioAllowed = data.limits.audio > 0 && size > 0 && size <= 25_000_000;
              const text = !!(session.segments.length || session.summary);
              const remote = data.items.find(
                (n) => session.sync?.owner === user.id && n.id === session.sync.id,
              );
              return (
                <div className="transfer-item" key={session.id}>
                  <label>
                    <input
                      type="checkbox"
                      checked={checked}
                      disabled={!text && !audioAllowed}
                      onChange={(e) => {
                        setSelected(
                          e.target.checked
                            ? [...selected, session.id]
                            : selected.filter((id) => id !== session.id),
                        );
                        if (e.target.checked && !text) setAudio([...audio, session.id]);
                        if (!e.target.checked) setAudio(audio.filter((id) => id !== session.id));
                      }}
                    />
                    <span>
                      <strong>{session.title}</strong>
                      <small>
                        {session.segments.length} segmen · {formatDate(session.created_at)}
                        {remote && ' · Ada salinan cloud'}
                      </small>
                    </span>
                  </label>
                  {!text && !audioAllowed && (
                    <p className="hint">
                      {size > 25_000_000 ? 'Rekaman melebihi 25 MB.' : 'Belum ada teks untuk disalin.'}{' '}
                      Tambahkan transkrip di Mode Privat.
                    </p>
                  )}
                  {checked && audioAllowed && (
                    <label className="transfer-audio">
                      <input
                        type="checkbox"
                        disabled={!text}
                        checked={audio.includes(session.id)}
                        onChange={(e) =>
                          setAudio(
                            e.target.checked
                              ? [...audio, session.id]
                              : audio.filter((id) => id !== session.id),
                          )
                        }
                      />
                      Sertakan rekaman ({formatBytes(size)})
                    </label>
                  )}
                </div>
              );
            })}
          </fieldset>
        ) : (
          <p className="hint">
            Belum ada catatan di perangkat ini.{' '}
            <Link className="underline" href="/app/private?start=text">
              Buat catatan
            </Link>
          </p>
        )}
        {!!sessions.length && (
          <button
            type="button"
            className={btnPrimary + ' self-start'}
            disabled={busy || !selected.length}
            onClick={review}
          >
            <Upload size={16} />
            Transfer{selected.length ? ' ' + selected.length + ' catatan' : ' ke cloud'}
          </button>
        )}
      </section>
      {notice && (
        <p role="status">
          {notice}{' '}
          {restored && (
            <Link className="text-action" href={'/app/private?open=' + restored}>
              Buka catatan
            </Link>
          )}
        </p>
      )}
      {!!errors.length && (
        <ul role="alert">
          {errors.map((error, i) => (
            <li key={i}>{error}</li>
          ))}
        </ul>
      )}
      <section className="panel stack">
        <h2>Salinan di cloud</h2>
        <p className="hint">
          {data.items.length} dari {data.limits.count} catatan · Teks{' '}
          {formatBytes(data.items.reduce((sum, n) => sum + n.text_bytes, 0))} dari{' '}
          {formatBytes(data.limits.text)}
          {data.limits.audio
            ? ' · Audio ' +
              formatBytes(data.items.reduce((sum, n) => sum + n.audio_bytes, 0)) +
              ' dari ' +
              formatBytes(data.limits.audio)
            : ' · Rekaman tetap di perangkat pada paket Gratis'}
        </p>
        {data.items.map((note) => (
          <div className="sync-item" key={note.id}>
            <div>
              <strong>{note.title}</strong>
              <small>
                {formatDate(note.updated_at)} · {note.audio_bytes ? 'Teks dan audio' : 'Teks'}
              </small>
            </div>
            <button
              className="text-action"
              disabled={busy}
              onClick={() => setAction({ kind: 'restore', note })}
            >
              <Download size={16} />
              Salin ke perangkat
            </button>
            <button
              className="icon-button"
              disabled={busy}
              aria-label={'Hapus salinan ' + note.title}
              onClick={() => setAction({ kind: 'remove', note })}
            >
              <Trash2 />
            </button>
          </div>
        ))}
      </section>
      <ConfirmDialog
        open={!!action}
        busy={busy}
        onCancel={() => setAction(null)}
        onConfirm={perform}
        danger={action?.kind === 'remove'}
        title={
          action?.kind === 'send'
            ? 'Transfer ke akun ini?'
            : action?.kind === 'restore'
              ? 'Salin ke perangkat ini?'
              : 'Hapus dari cloud?'
        }
        body={
          action?.kind === 'send' ? (
            <>
              <p>
                {action.entries.length} catatan ke {user.email}.{' '}
                {audioCount ? audioCount + ' rekaman ikut dikirim.' : 'Hanya teks yang dikirim.'} Salinan yang
                sudah ada akan diperbarui.
              </p>
              <ul className="transfer-review">
                {action.entries.map((e) => (
                  <li key={e.session.id}>{e.session.title}</li>
                ))}
              </ul>
            </>
          ) : action?.kind === 'restore' ? (
            'Salinan baru disimpan di browser ini, termasuk rekaman jika tersedia.'
          ) : (
            'Salinan ini akan dihapus dari akun. Catatan asli tetap di perangkat.'
          )
        }
        confirmLabel={
          action?.kind === 'send'
            ? 'Kirim ke cloud'
            : action?.kind === 'restore'
              ? 'Salin ke perangkat'
              : 'Hapus salinan'
        }
      />
    </div>
  );
}
