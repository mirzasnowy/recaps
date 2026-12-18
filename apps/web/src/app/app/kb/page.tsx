'use client';

import React from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch, putFileWithProgress } from '@/lib/api';
import { messageForError } from '@/lib/errors';
import { docStatusLabel, formatBytes, formatDate } from '@/lib/format';
import type { KbDocument, User } from '@/lib/types';
import AskBox from '@/components/AskBox';
import {
  Alert, Badge, btnPrimary, cardCls, ConfirmDialog, EmptyState, ErrorState,
  Field, inputCls, ProgressBar, Skeleton,
} from '@/components/ui';

const ACCEPT = '.pdf,.docx,.txt,.md,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain,text/markdown';
const OK_EXT = ['pdf', 'docx', 'txt', 'md'];

export default function KbPage() {
  const qc = useQueryClient();
  const docs = useQuery({
    queryKey: ['documents'],
    queryFn: () => apiFetch<{ items: KbDocument[] }>('/documents'),
    refetchInterval: (q) => {
      const items = q.state.data?.items || [];
      return items.some((d) => !['indexed', 'failed'].includes(d.status)) ? 3000 : false;
    },
  });
  const me = useQuery({ queryKey: ['me'], queryFn: () => apiFetch<User>('/me') });

  const [uploadPct, setUploadPct] = React.useState<number | null>(null);
  const [noteTitle, setNoteTitle] = React.useState('');
  const [noteText, setNoteText] = React.useState('');
  const [profile, setProfile] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [toDelete, setToDelete] = React.useState<KbDocument | null>(null);
  const fileRef = React.useRef<HTMLInputElement>(null);

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ['documents'] });
    qc.invalidateQueries({ queryKey: ['usage'] });
  };

  async function uploadDoc(file: File) {
    setError(null);
    setNotice(null);
    const ext = file.name.split('.').pop()?.toLowerCase() || '';
    if (!OK_EXT.includes(ext)) {
      setError('Format dokumen belum didukung. Pakai PDF, DOCX, TXT, atau MD. (kode: unsupported_format)');
      return;
    }
    setUploadPct(0);
    try {
      const up = await apiFetch<{ id: string; url: string; headers?: Record<string, string> }>(
        '/documents/upload-url',
        {
          method: 'POST',
          body: { filename: file.name, content_type: file.type || 'application/octet-stream', size_bytes: file.size },
        },
      );
      await putFileWithProgress(up.url, file, up.headers, setUploadPct);
      await apiFetch(`/documents/${up.id}/complete-upload`, { method: 'POST', body: {} });
      setNotice(`“${file.name}” terunggah dan sedang diindeks.`);
      invalidate();
    } catch (err) {
      setError(messageForError(err));
    } finally {
      setUploadPct(null);
      if (fileRef.current) fileRef.current.value = '';
    }
  }

  const noteMut = useMutation({
    mutationFn: () => apiFetch('/documents/note', { method: 'POST', body: { title: noteTitle.trim(), text: noteText.trim() } }),
    onSuccess: () => {
      setNoteTitle('');
      setNoteText('');
      setNotice('Catatan tersimpan dan sedang diindeks.');
      invalidate();
    },
    onError: (err) => setError(messageForError(err)),
  });
  const deleteMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/documents/${id}`, { method: 'DELETE' }),
    onSuccess: () => { setToDelete(null); invalidate(); },
    onError: (err) => setError(messageForError(err)),
  });
  const profileMut = useMutation({
    mutationFn: (profile_text: string) => apiFetch('/me', { method: 'PATCH', body: { profile_text } }),
    onSuccess: () => { setNotice('Profil konteks tersimpan.'); qc.invalidateQueries({ queryKey: ['me'] }); },
    onError: (err) => setError(messageForError(err)),
  });

  const items = docs.data?.items || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Knowledge base</h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-300">
          Dokumen ini dipakai AI untuk menyesuaikan jawaban. Hapus kapan saja.
        </p>
      </div>

      {notice ? <Alert kind="success">{notice}</Alert> : null}
      {error ? <Alert kind="error">{error}</Alert> : null}

      <div className="grid gap-5 lg:grid-cols-2">
        <section className={`${cardCls} space-y-4`} aria-label="Tambah dokumen">
          <h2 className="font-semibold">Upload dokumen</h2>
          <p className="text-sm text-zinc-600 dark:text-zinc-300">
            PDF, DOCX, TXT, atau MD. PDF hasil pindai tanpa lapisan teks belum bisa diindeks.
          </p>
          <div>
            <label htmlFor="doc-file" className="mb-1.5 block text-sm font-medium">Pilih dokumen</label>
            <input id="doc-file" ref={fileRef} type="file" accept={ACCEPT}
              className="block w-full text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-teal-700 file:px-4 file:py-2 file:font-medium file:text-white hover:file:bg-teal-800"
              onChange={(e) => { const f = e.target.files?.[0]; if (f) uploadDoc(f); }} />
          </div>
          {uploadPct !== null ? <ProgressBar pct={uploadPct} label="Mengunggah dokumen" /> : null}

          <div className="border-t border-zinc-100 pt-4 dark:border-zinc-800">
            <h3 className="font-medium">Tambah catatan manual</h3>
            <form className="mt-3 space-y-3"
              onSubmit={(e) => { e.preventDefault(); if (noteTitle.trim() && noteText.trim()) noteMut.mutate(); }}>
              <Field id="note-title" label="Judul catatan">
                <input id="note-title" className={inputCls} value={noteTitle} maxLength={200}
                  onChange={(e) => setNoteTitle(e.target.value)} placeholder="Mis. Konteks proyek Atlas" />
              </Field>
              <Field id="note-text" label="Isi catatan">
                <textarea id="note-text" rows={5} className={inputCls} value={noteText}
                  onChange={(e) => setNoteText(e.target.value)}
                  placeholder="Tulis hal yang perlu AI tahu: peranmu, proyek aktif, istilah internal, gaya jawaban…" />
              </Field>
              <button type="submit" className={btnPrimary}
                disabled={noteMut.isPending || !noteTitle.trim() || !noteText.trim()}>
                {noteMut.isPending ? 'Menyimpan…' : 'Simpan catatan'}
              </button>
            </form>
          </div>
        </section>

        <section className={`${cardCls} space-y-4`} aria-label="Profil konteks">
          <h2 className="font-semibold">Profil konteks</h2>
          <p className="text-sm text-zinc-600 dark:text-zinc-300">
            Kolom teks bebas, misalnya peran, proyek aktif, gaya jawaban yang diinginkan.
            Profil ini ikut dikirim sebagai konteks saat kamu bertanya.
          </p>
          {me.isPending ? <Skeleton rows={2} /> : null}
          {me.isError ? <ErrorState error={me.error} onRetry={() => me.refetch()} /> : null}
          {me.data ? (
            <form className="space-y-3"
              onSubmit={(e) => { e.preventDefault(); profileMut.mutate(profile ?? me.data.profile_text ?? ''); }}>
              <Field id="profile-text" label="Tentang kamu">
                <textarea id="profile-text" rows={6} className={inputCls}
                  value={profile ?? me.data.profile_text ?? ''}
                  onChange={(e) => setProfile(e.target.value)}
                  placeholder="Saya mahasiswa semester 6. Jawab dengan bahasa santai, sebutkan tenggat tugas bila disebut." />
              </Field>
              <button type="submit" className={btnPrimary} disabled={profileMut.isPending}>
                {profileMut.isPending ? 'Menyimpan…' : 'Simpan profil'}
              </button>
            </form>
          ) : null}
        </section>
      </div>

      <section aria-label="Daftar dokumen" className="space-y-3">
        <h2 className="text-lg font-semibold">Dokumenmu</h2>
        {docs.isPending ? <Skeleton rows={3} /> : null}
        {docs.isError ? <ErrorState error={docs.error} onRetry={() => docs.refetch()} /> : null}
        {docs.data && items.length === 0 ? (
          <EmptyState>
            Belum ada dokumen. Upload dokumen atau tambah catatan manual agar jawaban AI sesuai konteksmu.
          </EmptyState>
        ) : null}
        <ul className="space-y-3">
          {items.map((d) => (
            <li key={d.id} className={`${cardCls} !p-4`}>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="min-w-0">
                  <p className="truncate font-medium">{d.filename}</p>
                  <p className="mt-0.5 text-sm text-zinc-500">
                    {formatBytes(d.bytes ?? d.size_bytes)} · {formatDate(d.created_at)}
                    {d.status === 'failed' && d.error_code ? ` · kode: ${d.error_code}` : ''}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Badge tone={d.status === 'indexed' ? 'teal' : d.status === 'failed' ? 'red' : 'amber'}>
                    {docStatusLabel(d.status)}
                  </Badge>
                  <button type="button" onClick={() => setToDelete(d)}
                    aria-label={`Hapus dokumen ${d.filename}`}
                    className="rounded-lg px-2 py-1 text-sm text-red-700 hover:bg-red-50 focus-visible:outline-2 focus-visible:outline-red-600 dark:text-red-300 dark:hover:bg-red-950">
                    Hapus
                  </button>
                </div>
              </div>
            </li>
          ))}
        </ul>
      </section>

      <section className={cardCls} aria-label="Tanya knowledge base">
        <h2 className="font-semibold">Tanya knowledge base</h2>
        <p className="mb-4 mt-1 text-sm text-zinc-600 dark:text-zinc-300">
          Bertanya hanya ke dokumen dan profil konteksmu, tanpa rapat tertentu.
        </p>
        <AskBox endpoint="/ask" mode="post" useKbDefault showKbToggle={false}
          placeholder="Tanya dari dokumenmu…" />
      </section>

      <ConfirmDialog
        open={!!toDelete}
        title="Hapus dokumen ini?"
        body={`“${toDelete?.filename || ''}” dan indeksnya akan dihapus permanen dan tidak lagi dipakai AI.`}
        confirmLabel="Hapus permanen"
        danger
        busy={deleteMut.isPending}
        onCancel={() => setToDelete(null)}
        onConfirm={() => toDelete && deleteMut.mutate(toDelete.id)}
      />
    </div>
  );
}
