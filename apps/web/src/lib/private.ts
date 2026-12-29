/**
 * Mode Privat (V3): penyimpanan IndexedDB + ringkasan/Q&A ekstraktif lokal.
 * Semua berjalan di browser; tidak ada audio/transkrip yang dikirim ke server
 * untuk jalur lokal penuh. Kualitasnya lebih rendah dari mode Cloud dan itu
 * dinyatakan jujur di UI.
 */

export interface PrivateSegment {
  start_ms: number;
  end_ms: number;
  text: string;
  language?: 'id' | 'en' | null;
}

export type LocalTranscription = {
  id: string;
  language: string;
  model?: 'tiny' | 'base';
  state: 'running' | 'done' | 'failed' | 'cancelled';
  message?: string;
  processedSamples?: number;
};

export interface PrivateSession {
  id: string;
  title: string;
  created_at: string;
  summary?: string;
  sync?: { owner: string; revision: number; id: string };
  audio?: Blob | null;
  audio_type?: string;
  localTranscription?: LocalTranscription;
  segments: PrivateSegment[];
}

const DB_NAME = 'recaps-private';
const STORE = 'sessions';

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => {
      if (!req.result.objectStoreNames.contains(STORE)) {
        req.result.createObjectStore(STORE, { keyPath: 'id' });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

function tx<T>(mode: IDBTransactionMode, fn: (store: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  return openDb().then(
    (db) =>
      new Promise<T>((resolve, reject) => {
        const t = db.transaction(STORE, mode);
        const req = fn(t.objectStore(STORE));
        req.onerror = () => reject(req.error);
        t.oncomplete = () => { resolve(req.result as T); db.close(); };
    t.onabort = () => { reject(t.error); db.close(); };
      }),
  );
}

export const privateStore = {
  updateTranscription: async (
    id: string, transcription: LocalTranscription, update: (session: PrivateSession) => PrivateSegment[],
    starting = false, previousId?: string,
  ): Promise<PrivateSession | undefined> => {
    const db = await openDb();
    try {
      return await new Promise((resolve, reject) => {
        let saved: PrivateSession | undefined;
        const transaction = db.transaction(STORE, 'readwrite');
        const store = transaction.objectStore(STORE);
        const request = store.get(id);
        request.onsuccess = () => {
          const session: PrivateSession | undefined = request.result;
          if (!session || (starting && session.localTranscription?.id !== previousId) || (!starting && (
            session.localTranscription?.id !== transcription.id ||
            session.localTranscription.state !== 'running'
          ))) return;
          const segments = update(session);
          saved = { ...session, segments, localTranscription: transcription,
            summary: segments === session.segments ? session.summary : undefined };
          store.put(saved);
        };
        transaction.oncomplete = () => resolve(saved);
        transaction.onabort = () => reject(transaction.error);
      });
    } finally { db.close(); }
  },
  // Update only transfer metadata. Another tab may have edited or removed the note.
  setSync: async (id: string, sync: PrivateSession['sync']) => {
    const db = await openDb();
    try {
      await new Promise<void>((resolve, reject) => {
        const transaction = db.transaction(STORE, 'readwrite');
        const store = transaction.objectStore(STORE);
        const request = store.get(id);
        request.onsuccess = () => {
          if (request.result) store.put({ ...request.result, sync });
        };
        transaction.oncomplete = () => resolve();
        transaction.onabort = () => reject(transaction.error);
      });
    } finally { db.close(); }
  },
  list: () =>
    tx<PrivateSession[]>('readonly', (s) => s.getAll() as IDBRequest<PrivateSession[]>).then((rows) =>
      rows.sort((a, b) => b.created_at.localeCompare(a.created_at)),
    ),
  save: (session: PrivateSession) => tx('readwrite', (s) => s.put(session)),
  remove: (id: string) => tx('readwrite', (s) => s.delete(id)),
  clearAll: () => tx('readwrite', (s) => s.clear()),
};

const STOPWORDS = new Set(
  ('yang dan di ke dari ini itu untuk dengan pada adalah tidak ada akan saya kami kita mereka dia ' +
    'juga sudah atau karena tapi jadi kalau bisa lebih sangat hanya saja lagi masih harus ingin mau ' +
    'the a an and or of to in is are was were be been it this that with for on as at by we you i they he she ' +
    'ya oke ok nah terus lalu kemudian tersebut dalam tentang seperti antara setelah sebelum saat ketika')
    .split(' '),
);

export function tokenize(text: string): string[] {
  return text
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\s]/gu, ' ')
    .split(/\s+/)
    .filter((w) => w.length > 2 && !STOPWORDS.has(w));
}

function splitSentences(segments: PrivateSegment[]): { text: string; start_ms: number }[] {
  const out: { text: string; start_ms: number }[] = [];
  for (const seg of segments) {
    const parts = seg.text.split(/(?<=[.!?])\s+/).map((s) => s.trim()).filter(Boolean);
    for (const p of parts.length ? parts : [seg.text.trim()].filter(Boolean)) {
      out.push({ text: p, start_ms: seg.start_ms });
    }
  }
  return out;
}

export interface LocalSummary {
  points: { text: string; start_ms: number }[];
  decisions: { text: string; start_ms: number }[];
  actions: { text: string; start_ms: number }[];
  questions: { text: string; start_ms: number }[];
}

/** Ringkasan ekstraktif: skor kalimat dari frekuensi kata penting (TF). */
export function summarizeLocal(segments: PrivateSegment[]): LocalSummary {
  const sentences = splitSentences(segments);
  const freq = new Map<string, number>();
  for (const s of sentences) for (const w of tokenize(s.text)) freq.set(w, (freq.get(w) || 0) + 1);
  const scored = sentences.map((s, idx) => {
    const words = tokenize(s.text);
    const score = words.reduce((acc, w) => acc + (freq.get(w) || 0), 0) / Math.max(1, Math.sqrt(words.length));
    return { ...s, idx, score };
  });
  const top = [...scored].sort((a, b) => b.score - a.score).slice(0, 7).sort((a, b) => a.idx - b.idx);
  const pick = (re: RegExp) =>
    sentences.filter((s) => re.test(s.text)).slice(0, 10).map(({ text, start_ms }) => ({ text, start_ms }));
  return {
    points: top.map(({ text, start_ms }) => ({ text, start_ms })),
    decisions: pick(/\b(diputuskan|keputusan|sepakat|disetujui|setuju|final|decided|agreed|approved)\b/i),
    actions: pick(/\b(akan|harus|tolong|deadline|tenggat|sebelum|paling lambat|action item|tugas|follow up|kirim|buat|siapkan|cek|periksa)\b/i),
    questions: sentences.filter((s) => s.text.includes('?')).slice(0, 10),
  };
}

const DECISION_ORDINAL = /\b(?:keputus(?:an)?\s+(?:yang\s+)?(?:pertama|kedua|ketiga|ke-?[1-3])|(?:first|second|third)\s+decision|decision\s+[1-3])\b/gi;

function decisionNumber(label: string): number {
  if (/\b(?:pertama|first|1)\b|ke-?1$/i.test(label)) return 1;
  if (/\b(?:kedua|second|2)\b|ke-?2$/i.test(label)) return 2;
  return 3;
}

export interface LocalAnswer {
  missingDecisions?: number[];
  found: boolean;
  hits: { text: string; start_ms: number; end_ms: number; score: number }[];
}

/** Q&A ekstraktif lokal: peringkat segmen berdasarkan tumpang tindih kata kunci. */
export function answerLocal(question: string, segments: PrivateSegment[]): LocalAnswer {
  const labels = [...new Set(Array.from(question.matchAll(DECISION_ORDINAL), (m) => decisionNumber(m[0])))];
  if (labels.length >= 2) {
    const evidence = new Map<number, LocalAnswer['hits'][number]>();
    for (const [segmentIndex, seg] of segments.entries()) {
      const markers = Array.from(seg.text.matchAll(DECISION_ORDINAL));
      markers.forEach((marker, i) => {
        const number = decisionNumber(marker[0]);
        if (!labels.includes(number) || evidence.has(number) || marker.index == null) return;
        const end = markers[i + 1]?.index ?? seg.text.length;
        let body = seg.text.slice(marker.index + marker[0].length, end)
          .replace(/(?:[\s,;]+)(?:dan|serta|and)\s*$/i, '').trimEnd();
        let endMs = seg.end_ms;
        // A pause can put the rest of the same sentence in the next ASR row.
        if (i === markers.length - 1 && /[,;:]$/.test(body)) {
          const next = segments[segmentIndex + 1];
          if (next && next.start_ms - endMs <= 1000 && /^\p{Ll}/u.test(next.text.trim()) &&
            !Array.from(next.text.matchAll(DECISION_ORDINAL)).length) {
            body += ' ' + next.text.trim();
            endMs = next.end_ms;
          }
        }
        if (body.includes('?') || tokenize(body).length < 2) return;
        evidence.set(number, {
          text: (marker[0] + body).trim(), start_ms: seg.start_ms, end_ms: endMs, score: 1,
        });
      });
    }
    const hits = labels.flatMap((label) => evidence.get(label) ?? []);
    return { found: hits.length > 0, hits, missingDecisions: labels.filter((label) => !evidence.has(label)) };
  }

  const qWords = new Set(tokenize(question));
  if (!qWords.size || !segments.length) return { found: false, hits: [] };
  const hits = segments
    .map((seg) => {
      const words = tokenize(seg.text);
      const overlap = words.filter((w) => qWords.has(w)).length;
      const unique = new Set(words.filter((w) => qWords.has(w))).size;
      const score = unique * 2 + overlap;
      return { text: seg.text, start_ms: seg.start_ms, end_ms: seg.end_ms, score, unique };
    })
    .filter((h) => h.unique >= Math.min(2, qWords.size) || (qWords.size === 1 && h.unique === 1))
    .sort((a, b) => b.score - a.score)
    .slice(0, 4)
    .sort((a, b) => a.start_ms - b.start_ms)
    .map(({ text, start_ms, end_ms, score }) => ({ text, start_ms, end_ms, score }));
  return { found: hits.length > 0, hits };
}

/** Potongan teks paling relevan, untuk pilihan eksplisit "Jawab AI cloud". */
export function relevantContext(question: string, segments: PrivateSegment[]): PrivateSegment[] {
  const ans = answerLocal(question, segments);
  if (ans.hits.length) {
    return ans.hits.map((h) => ({ start_ms: h.start_ms, end_ms: h.end_ms, text: h.text }));
  }
  return segments.slice(-5);
}
