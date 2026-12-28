import type { PrivateSegment } from './private';

const revision = 'ff4177021cc41f7db950912b73ea4fdf7d01d8e7';
const model = 'onnx-community/whisper-tiny';
const runtime = '/whisper-core/3.8.1/';
const root = 'https://huggingface.co/' + model + '/resolve/' + revision + '/';
const cacheName = 'whisper-local-v1-' + revision;
const files = [
  '/whisper-worker.mjs?v=8',
  ...['transformers.min.js', 'ort-wasm-simd-threaded.jsep.mjs', 'ort-wasm-simd-threaded.jsep.wasm'].map(
    (name) => runtime + name,
  ),
  ...[
    'config.json',
    'generation_config.json',
    'preprocessor_config.json',
    'tokenizer.json',
    'tokenizer_config.json',
    'onnx/encoder_model_quantized.onnx',
    'onnx/decoder_model_merged_quantized.onnx',
  ].map((name) => root + name),
];

export function canUseWhisper() {
  return (
    window.isSecureContext &&
    'caches' in window &&
    typeof Worker !== 'undefined' &&
    typeof WebAssembly !== 'undefined' &&
    typeof OfflineAudioContext !== 'undefined'
  );
}

export async function installed() {
  if (!canUseWhisper()) return false;
  const cache = await caches.open(cacheName);
  const urls = new Set((await cache.keys()).map((key) => key.url));
  return files.every((file) => urls.has(new URL(file, location.origin).href));
}

export async function removeWhisper() {
  await caches.delete(cacheName);
}

export async function downloadWhisper(signal: AbortSignal, progress: (percent: number) => void) {
  const cache = await caches.open(cacheName);
  let received = 0;
  for (const file of files) {
    signal.throwIfAborted();
    const existing = await cache.match(file);
    if (existing) {
      received += Number(existing.headers.get('content-length') || 0);
      continue;
    }
    const response = await fetch(file, {
      signal,
      credentials: 'omit',
      referrerPolicy: 'no-referrer',
      cache: 'no-store',
    });
    if (!response.ok || !response.body) throw new Error('download');
    const reader = response.body.getReader();
    const parts: ArrayBuffer[] = [];
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      received += value.byteLength;
      if (received > 75000000) throw new Error('size');
      parts.push(value.slice().buffer);
      progress(Math.min(99, Math.floor(received / 660000)));
    }
    const blob = new Blob(parts);
    if (!blob.size) throw new Error('empty');
    await cache.put(file, new Response(blob, { headers: { 'content-length': String(blob.size) } }));
  }
  if (!(await installed())) throw new Error('cache');
  progress(100);
}

async function decodeMono(blob: Blob): Promise<Float32Array> {
  const decoder = new OfflineAudioContext(1, 1, 16000);
  let decoded: AudioBuffer;
  try {
    decoded = await decoder.decodeAudioData(await blob.arrayBuffer());
  } catch {
    throw new Error('Browser tidak bisa membaca audio ini. Coba file WAV atau MP3 yang lebih pendek.');
  }
  if (!decoded.length) throw new Error('Rekaman ini tidak berisi audio.');
  if (decoded.duration > 30 * 60) {
    throw new Error('Transkripsi di perangkat mendukung hingga 30 menit per file. Bagi rekaman menjadi beberapa bagian.');
  }
  const samples = decoded.getChannelData(0).slice();
  for (let ch = 1; ch < decoded.numberOfChannels; ch++) {
    const values = decoded.getChannelData(ch);
    for (let i = 0; i < samples.length; i++) samples[i] += values[i];
  }
  if (decoded.numberOfChannels > 1)
    for (let i = 0; i < samples.length; i++) samples[i] /= decoded.numberOfChannels;
  // Detect digital silence without allocating a second audio buffer.
  if (!samples.some((sample) => Math.abs(sample) > 0.001)) {
    throw new Error('Tidak ada suara yang terbaca. Periksa volume rekaman atau gunakan file lain. Rekaman masih tersimpan.');
  }
  return samples;
}

export async function recognizeHere(
  blob: Blob,
  language: string,
  signal: AbortSignal,
  status: (text: string) => void,
  checkpoint?: (segments: PrivateSegment[]) => Promise<void>,
): Promise<PrivateSegment[]> {
  if (!(await installed())) throw new Error('Unduh Whisper di Atur AI dulu. Rekaman tetap di perangkat ini.');
  const cache = await caches.open(cacheName);
  const script = await cache.match(files[0]);
  if (!script) throw new Error('Buka Atur AI dan unduh ulang Whisper.');
  signal.throwIfAborted();
  status('Menyiapkan audio…');
  const samples = await decodeMono(blob);
  const url = URL.createObjectURL(new Blob([await script.arrayBuffer()], { type: 'text/javascript' }));
  let worker: Worker | undefined;
  let timer: number | undefined;
  status('Memuat Whisper dari perangkat…');
  try {
    signal.throwIfAborted();
    worker = new Worker(url, { type: 'module', name: 'Whisper' });
    const job = worker;
    return await new Promise<PrivateSegment[]>((resolve, reject) => {
      let saved = Promise.resolve();
      const valid = (input: unknown): PrivateSegment[] => Array.isArray(input)
        ? input.filter((segment: PrivateSegment) =>
          typeof segment?.text === 'string' && !!segment.text.trim() &&
          Number.isFinite(segment.start_ms) && Number.isFinite(segment.end_ms) &&
          segment.start_ms >= 0 && segment.end_ms > segment.start_ms)
        : [];
      const failed = () =>
        reject(
          new Error(
            'Whisper belum bisa berjalan. Tutup tab lain atau coba di laptop. Rekaman tetap tersimpan.',
          ),
        );
      const watchdog = () => {
        window.clearTimeout(timer);
        timer = window.setTimeout(failed, 5 * 60 * 1000);
      };
      watchdog();
      job.onerror = failed;
      job.onmessageerror = failed;
      signal.addEventListener('abort', () => reject(signal.reason), { once: true });
      job.onmessage = ({ data }) => {
        watchdog();
        if (data.checkpoint) {
          if (checkpoint) {
            const batch = valid(data.checkpoint);
            if (batch.length) {
              saved = saved.then(() => checkpoint(batch));
              void saved.catch(reject);
            }
          }
          return;
        }
        if (data.error === 'inference') {
          return reject(new Error(
            'Whisper gagal mengenali audio. Pilih bahasa yang sesuai, coba klip yang lebih pendek, atau tambahkan teks manual. Rekaman masih tersimpan.',
          ));
        }
        if (data.error) return failed();
        if (data.progress != null)
          return status('Membuat transkrip di perangkat…' + (data.progress ? ' ' + data.progress + '%' : ''));
        const segments = valid(data.segments);
        if (!segments.length)
          return reject(new Error(
            'Whisper tidak menemukan ucapan. Putar rekaman untuk memeriksa suara, lalu coba Deteksi otomatis atau file lain. Rekaman masih tersimpan.',
          ));
        void saved.then(() => resolve(segments), reject);
      };
      job.postMessage(
        { samples, language, model, revision, runtime: new URL(runtime, location.origin).href, cacheName },
        [samples.buffer],
      );
    });
  } finally {
    window.clearTimeout(timer);
    worker?.terminate();
    URL.revokeObjectURL(url);
  }
}
