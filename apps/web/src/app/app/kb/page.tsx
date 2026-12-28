'use client';
import { Friend } from '@/components/Cast';
import { RoomHeading } from '@/components/RoomHeading';

import { Files, Upload, Trash2 } from 'lucide-react';
import React from 'react';
import { useMutation, useInfiniteQuery, useQuery, useQueryClient } from '@tanstack/react-query';
import { currentUser, apiFetch, putFileWithProgress } from '@/lib/api';
import { errorCodeOf, friendlyMessage, messageForError } from '@/lib/errors';
import { uploadFingerprint } from '@/lib/upload-fingerprint';
import { docStatusLabel, formatBytes, formatDate } from '@/lib/format';
import type { KbDocument } from '@/lib/types';
import AskBox from '@/components/AskBox';
import {
  Alert,
  Badge,
  btnPrimary,
  cardCls,
  ConfirmDialog,
  EmptyState,
  ErrorState,
  Field,
  inputCls,
  ProgressBar,
  Skeleton,
} from '@/components/ui';

const ACCEPT =
  '.pdf,.docx,.txt,.md,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain,text/markdown';
const types: Record<string, string> = {
  pdf: 'application/pdf',
  docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  txt: 'text/plain',
  md: 'text/markdown',
};

export default function KbPage() {
  const qc = useQueryClient();
  const docs = useInfiniteQuery({
    queryKey: ['documents'],
    queryFn: ({ pageParam }) =>
      apiFetch<{ items: KbDocument[]; next_cursor: string | null }>(
        '/documents?limit=20' + (pageParam ? '&cursor=' + encodeURIComponent(pageParam) : ''),
      ),
    initialPageParam: '',
    getNextPageParam: (page) => page.next_cursor || undefined,
    refetchInterval: (q) => {
      const items = q.state.data?.pages.flatMap((p) => p.items) || [];
      return items.some((d) => !['indexed', 'failed'].includes(d.status)) ? 3000 : false;
    },
  });
  const me = useQuery({ queryKey: ['me'], queryFn: currentUser });

  const [uploadPct, setUploadPct] = React.useState<number | null>(null);
  const [noteTitle, setNoteTitle] = React.useState('');
  const [noteText, setNoteText] = React.useState('');
  const [profile, setProfile] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | { documentId: string } | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [toDelete, setToDelete] = React.useState<KbDocument | null>(null);
  const [duplicate, setDuplicate] = React.useState<
    { kind: 'file'; file: File } | { kind: 'note'; title: string; text: string } | null
  >(null);
  const fileRef = React.useRef<HTMLInputElement>(null);

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ['documents'] });
    qc.invalidateQueries({ queryKey: ['usage'] });
  };

  async function uploadDoc(file: File, allowDuplicate = false) {
    setError(null);
    setNotice(null);
    const ext = file.name.split('.').pop()?.toLowerCase() || '';
    if (!Object.hasOwn(types, ext)) {
      setError(
        'Format dokumen belum didukung. Pakai PDF, DOCX, TXT, atau MD. (kode: unsupported_format)',
      );
      return;
    }
    if (file.size === 0 || file.size > 50_000_000) {
      setError(file.size === 0 ? 'File dokumen kosong.' : 'File dokumen terlalu besar.');
      return;
    }
    setUploadPct(0);
    try {
      const fingerprint = await uploadFingerprint(file);
      const up = await apiFetch<{ id: string; url: string; headers?: Record<string, string> }>(
        '/documents/upload-url',
        {
          method: 'POST',
          body: { filename: file.name, content_type: types[ext], size_bytes: file.size,
            content_fingerprint: fingerprint, allow_duplicate: allowDuplicate },
        },
      );
      await putFileWithProgress(up.url, file, up.headers, setUploadPct);
      await apiFetch(`/documents/${up.id}/complete-upload`, { method: 'POST', body: {} });
      setNotice({ documentId: up.id });
      invalidate();
    } catch (err) {
      if (errorCodeOf(err) === 'duplicate_content') setDuplicate({ kind: 'file', file });
      else setError(messageForError(err));
    } finally {
      setUploadPct(null);
      if (fileRef.current) fileRef.current.value = '';
    }
  }

  const noteMut = useMutation({
    mutationFn: (draft: { title: string; text: string; allow_duplicate?: boolean }) =>
      apiFetch('/documents/note', {
        method: 'POST',
        body: draft,
      }),
    onSuccess: () => {
      setNoteTitle('');
      setNoteText('');
      setNotice('Catatan tersimpan dan sedang diindeks.');
      invalidate();
    },
    onError: (err, draft) => {
      if (errorCodeOf(err) === 'duplicate_content') setDuplicate({ kind: 'note', ...draft });
      else setError(messageForError(err));
    },
  });
  const deleteMut = useMutation({
    mutationFn: (id: string) => apiFetch(`/documents/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      setToDelete(null);
      invalidate();
    },
    onError: (err) => setError(messageForError(err)),
  });
  const profileMut = useMutation({
    mutationFn: (profile_text: string) => apiFetch('/me', { method: 'PATCH', body: { profile_text } }),
    onSuccess: () => {
      setNotice('Profil konteks tersimpan.');
      qc.invalidateQueries({ queryKey: ['me'] });
    },
    onError: (err) => setError(messageForError(err)),
  });

  const [selection, setSelection] = React.useState('File');
  const items = docs.data?.pages.flatMap((p) => p.items) || [];
  const uploaded = notice && typeof notice !== 'string'
    ? items.find((doc) => doc.id === notice.documentId)
    : null;

  return (
    <div className="stack room">
      <RoomHeading room="references" title="Referensi" description="Tambahkan dokumen, catatan, atau profil sebagai sumber jawaban AI." />
      {typeof notice === 'string' && <Alert kind="success">{notice}</Alert>}
      {uploaded && uploaded.status !== 'failed' && (
        <Alert kind="success">
          “{uploaded.filename}” {uploaded.status === 'indexed' ? 'siap digunakan.' : 'sedang diindeks.'}
        </Alert>
      )}
      {error && !toDelete && <Alert kind="error">{error}</Alert>}
      <div className="twins reference-room">
        <div className="stack">
          <section className="panel stack">
            <h2>Tambah referensi</h2>
            <div className="segments">
              {['File', 'Catatan', 'Profil'].map((label) => (
                <button
                  key={label}
                  aria-pressed={selection === label}
                  onClick={() => setSelection(label)}
                >
                  {label}
                </button>
              ))}
            </div>
            {selection === 'File' ? (
              <div className="stack appear">
                <button
                  className="dropzone compact"
                  onClick={() => fileRef.current?.click()}
                  disabled={uploadPct !== null}
                >
                  <Friend index={2} size={96} />
                  <strong className="row">
                    <Upload size={17} />
                    Pilih dokumen
                  </strong>
                  <span>PDF, DOCX, TXT, MD</span>
                </button>
                <input
                  hidden
                  aria-label="Pilih dokumen"
                  ref={fileRef}
                  type="file"
                  accept={ACCEPT}
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    e.target.value = '';
                    if (f) uploadDoc(f);
                  }}
                />
                <p className="hint">
                  Pilih PDF yang teksnya bisa disalin. Hasil pindai tanpa teks belum didukung.
                </p>
              </div>
            ) : selection === 'Catatan' ? (
              <div className="appear">
                <form
                  className="mt-3 space-y-3"
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (noteTitle.trim() && noteText.trim())
                      noteMut.mutate({ title: noteTitle.trim(), text: noteText.trim() });
                  }}
                >
                  <Field id="note-title" label="Judul catatan">
                    <input
                      id="note-title"
                      className={inputCls}
                      value={noteTitle}
                      maxLength={200}
                      onChange={(e) => setNoteTitle(e.target.value)}
                      placeholder="Mis. Konteks proyek Atlas"
                    />
                  </Field>
                  <Field id="note-text" label="Isi catatan">
                    <textarea
                      id="note-text"
                      rows={5}
                      className={inputCls}
                      value={noteText}
                      onChange={(e) => setNoteText(e.target.value)}
                      placeholder="Tulis hal yang perlu AI tahu: peranmu, proyek aktif, istilah internal, gaya jawaban…"
                    />
                  </Field>
                  <button
                    type="submit"
                    className={btnPrimary}
                    disabled={noteMut.isPending || !noteTitle.trim() || !noteText.trim()}
                  >
                    {noteMut.isPending ? 'Menyimpan…' : 'Simpan catatan'}
                  </button>
                </form>
              </div>
            ) : (
              <div className="appear">
                <p className="text-sm text-zinc-600 dark:text-zinc-300">
                  Kolom teks bebas, misalnya peran, proyek aktif, gaya jawaban yang diinginkan. Profil
                  ini ikut dikirim sebagai konteks saat kamu bertanya.
                </p>
                {me.isPending ? <Skeleton rows={2} /> : null}
                {me.isError ? <ErrorState error={me.error} onRetry={() => me.refetch()} /> : null}
                {me.data ? (
                  <form
                    className="space-y-3"
                    onSubmit={(e) => {
                      e.preventDefault();
                      profileMut.mutate(profile ?? me.data.profile_text ?? '');
                    }}
                  >
                    <Field id="profile-text" label="Tentang kamu">
                      <textarea
                        id="profile-text"
                        rows={6}
                        className={inputCls}
                        value={profile ?? me.data.profile_text ?? ''}
                        onChange={(e) => setProfile(e.target.value)}
                        placeholder="Saya mahasiswa semester 6. Jawab dengan bahasa santai, sebutkan tenggat tugas bila disebut."
                      />
                    </Field>
                    <button type="submit" className={btnPrimary} disabled={profileMut.isPending}>
                      {profileMut.isPending ? 'Menyimpan…' : 'Simpan profil'}
                    </button>
                  </form>
                ) : null}
              </div>
            )}
            {uploadPct !== null && <ProgressBar pct={uploadPct} label="Mengunggah dokumen" />}
          </section>
        </div>
        <div className="stack">
          <section className={cardCls + ' ask-docs'}>
            <h2>Tanya Recaps</h2>
            <p className="muted mt-1 mb-4">Cari jawaban dari referensi dan profilmu.</p>
            <AskBox
              endpoint="/ask"
              mode="post"
              useKbDefault
              showKbToggle={false}
              placeholder="Tanya dari dokumenmu…"
            />
          </section>
          <section className="panel">
            <h2>
              Dokumen saya{' '}
              {items.length > 0 && (
                <small>
                  {items.length}
                  {docs.hasNextPage ? '+' : ''}
                </small>
              )}
            </h2>
            {docs.isPending && <Skeleton />}
            {docs.isError && <ErrorState error={docs.error} onRetry={() => docs.refetch()} />}
            {docs.data && !items.length && (
              <EmptyState>Dokumen dan catatan yang kamu tambahkan akan muncul di sini.</EmptyState>
            )}
            <ul className="records">
              {items.map((d) => (
                <li key={d.id}>
                  <span className="record-symbol">
                    <Files />
                  </span>
                  <span className="flex-1">
                    <strong>{d.filename}</strong>
                    <small>
                      {formatBytes(d.bytes ?? d.size_bytes)} · {formatDate(d.created_at)}
                    </small>
                    {d.status === 'failed' && (
                      <small>
                        {d.error_code === 'unsupported_format'
                          ? 'Periksa format dokumen. Gunakan PDF, DOCX, TXT, atau MD.'
                          : friendlyMessage(d.error_code, 'Dokumen gagal diproses. Coba unggah ulang.')}
                      </small>
                    )}
                  </span>
                  <Badge
                    tone={d.status === 'indexed' ? 'teal' : d.status === 'failed' ? 'red' : 'amber'}
                  >
                    {docStatusLabel(d.status)}
                  </Badge>
                  <button
                    className="icon-button remove"
                    onClick={() => {
                      setError(null);
                      setToDelete(d);
                    }}
                    aria-label={'Hapus dokumen ' + d.filename}
                  >
                    <Trash2 />
                  </button>
                </li>
              ))}
            </ul>
            {docs.hasNextPage && (
              <button
                type="button"
                className="button secondary mt-4"
                onClick={() => docs.fetchNextPage()}
                disabled={docs.isFetchingNextPage}
              >
                {docs.isFetchingNextPage ? 'Memuat…' : 'Muat lebih banyak'}
              </button>
            )}
          </section>
        </div>
      </div>
      <ConfirmDialog
        open={!!duplicate} title="Isi referensi sudah ada"
        body="Referensi dengan isi yang sama sudah ada di akunmu. Simpan salinan lagi?"
        confirmLabel="Simpan salinan" onCancel={() => setDuplicate(null)}
        onConfirm={() => {
          const draft = duplicate;
          setDuplicate(null);
          if (draft?.kind === 'file') void uploadDoc(draft.file, true);
          if (draft?.kind === 'note') noteMut.mutate({
            title: draft.title, text: draft.text, allow_duplicate: true,
          });
        }}
      />
      <ConfirmDialog
        open={!!toDelete}
        title="Hapus dokumen ini?"
        body={
          <>
            <p>“{toDelete?.filename}” dan indeksnya akan dihapus permanen.</p>
            {error && <Alert kind="error">{error}</Alert>}
          </>
        }
        confirmLabel="Hapus permanen"
        danger
        busy={deleteMut.isPending}
        onCancel={() => setToDelete(null)}
        onConfirm={() => toDelete && deleteMut.mutate(toDelete.id)}
      />
    </div>
  );
}
